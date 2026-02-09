import httpx
import asyncio
import os
from dotenv import load_dotenv
from langgraph.graph import StateGraph, END
from typing import TypedDict, List, Annotated
import operator

load_dotenv()
DEEPSEEK_KEY = os.getenv("DEEPSEEK_API_KEY")

# =============================================================================
# STATE DEFINITION
# =============================================================================

class AgentState(TypedDict):
    """Shared state between all agents"""
    feature_request: str
    spec: str
    code: str
    tests: str
    review: str
    review_feedback: Annotated[List[str], operator.add]
    approved: bool
    iteration: int

# =============================================================================
# API HELPER
# =============================================================================

async def call_deepseek(
    prompt: str, 
    system: str = "", 
    model: str = "deepseek-chat",
    temperature: float = 0.7
) -> str:
    """
    Call DeepSeek API
    
    Args:
        prompt: The user prompt
        system: System prompt (role definition)
        model: deepseek-chat or deepseek-coder
        temperature: 0.0-1.0 (lower = more focused)
    """
    async with httpx.AsyncClient(timeout=90.0) as client:
        try:
            response = await client.post(
                "https://api.deepseek.com/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {DEEPSEEK_KEY}",
                    "Content-Type": "application/json"
                },
                json={
                    "model": model,
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": prompt}
                    ],
                    "temperature": temperature,
                    "max_tokens": 8000
                }
            )
            
            if response.status_code != 200:
                raise Exception(f"API error: {response.status_code} - {response.text}")
            
            return response.json()["choices"][0]["message"]["content"]
            
        except httpx.TimeoutException:
            print("⏱️  Request timed out. Retrying...")
            await asyncio.sleep(2)
            # Retry once
            return await call_deepseek(prompt, system, model, temperature)
        except Exception as e:
            print(f"❌ API call failed: {e}")
            raise

# =============================================================================
# AGENTS
# =============================================================================

async def spec_agent(state: AgentState) -> dict:
    """Agent 1: Write technical specification"""
    print("\n" + "="*70)
    print("📝 AGENT 1: Creating Specification")
    print("="*70)
    
    prompt = f"""
Create a detailed technical specification for:

{state['feature_request']}

Your spec MUST include these sections:

## Feature Overview
[1-2 sentence summary]

## User-Facing Behavior
- Exactly what the user sees/does
- UI elements or API responses

## Technical Requirements
- Data structures needed
- Functions/endpoints to create
- External dependencies

## Success Criteria (testable)
- [ ] Specific, measurable criterion 1
- [ ] Specific, measurable criterion 2
- [ ] Specific, measurable criterion 3

## Edge Cases & Error Handling
- Invalid input scenario 1 → expected behavior
- Error condition 2 → expected behavior
- Boundary case 3 → expected behavior

## Out of Scope
- What this feature does NOT do

Be concrete and specific. Use examples.
"""

    system = """You are a senior technical specification writer.
You write clear, unambiguous specs that require no follow-up questions.
You think about edge cases and error scenarios upfront."""

    spec = await call_deepseek(prompt, system, model="deepseek-chat", temperature=0.3)
    
    # Save output
    os.makedirs("outputs", exist_ok=True)
    with open("outputs/01_spec.md", "w") as f:
        f.write(spec)
    
    print(f"✅ Spec created ({len(spec)} chars)")
    print(f"📄 Saved: outputs/01_spec.md")
    
    return {"spec": spec}


async def coder_agent(state: AgentState) -> dict:
    """Agent 2: Write implementation code"""
    print("\n" + "="*70)
    print(f"💻 AGENT 2: Writing Code (Iteration {state['iteration'] + 1})")
    print("="*70)
    
    # Include feedback from previous iteration
    feedback_section = ""
    if state.get('review_feedback'):
        feedback_section = f"""
⚠️ PREVIOUS REVIEW FEEDBACK - ADDRESS THESE ISSUES:
{chr(10).join(state['review_feedback'])}

"""
    
    prompt = f"""
Implement this specification:

{state['spec']}

{feedback_section}

REQUIREMENTS:
1. Write complete, production-ready code (Python, TypeScript, or language of your choice)
2. Include ALL imports and dependencies
3. Add comprehensive error handling (try/catch, validation, etc.)
4. Add docstrings/comments explaining complex logic
5. NO placeholders like "// TODO" or "// ... rest"
6. Make it actually runnable

Format:
```language
[your complete code here]
```

Then briefly explain your implementation approach.
"""

    system = """You are a senior software engineer with 10+ years experience.
You write clean, maintainable, production-ready code.
You handle edge cases and errors properly.
You NEVER use placeholders or incomplete code."""

    code = await call_deepseek(
        prompt, 
        system, 
        model="deepseek-coder",  # Use the code-specialized model
        temperature=0.3  # Lower temperature for more consistent code
    )
    
    iteration = state['iteration'] + 1
    with open(f"outputs/02_code_v{iteration}.md", "w") as f:
        f.write(code)
    
    print(f"✅ Code written ({len(code)} chars)")
    print(f"📄 Saved: outputs/02_code_v{iteration}.md")
    
    return {"code": code, "iteration": iteration}


async def reviewer_agent(state: AgentState) -> dict:
    """Agent 3: Review code for bugs and issues"""
    print("\n" + "="*70)
    print(f"🔍 AGENT 3: Reviewing Code")
    print("="*70)
    
    prompt = f"""
Perform a thorough code review.

SPECIFICATION:
{state['spec']}

CODE TO REVIEW:
{state['code']}

Review checklist:
✅ CORRECTNESS - Does it fully implement the spec?
🔒 SECURITY - Any vulnerabilities? (SQL injection, XSS, hardcoded secrets, etc.)
🐛 BUGS - Logic errors? Edge cases not handled?
⚡ PERFORMANCE - Obvious inefficiencies? (N+1 queries, unnecessary loops)
📖 READABILITY - Is it maintainable? Comments where needed?

OUTPUT FORMAT (strict):

DECISION: APPROVED / NEEDS_CHANGES

ISSUES (if any):
- [CRITICAL] Specific issue with location → Suggested fix
- [HIGH] Specific issue with location → Suggested fix
- [MEDIUM] Specific issue with location → Suggested fix
- [LOW] Specific issue with location → Suggested fix

If approved, just write:
DECISION: APPROVED
[Brief positive feedback]
"""

    system = """You are a meticulous senior code reviewer.
You catch security holes, logic bugs, and design issues.
You are specific and actionable in your feedback.
You reference specific lines/sections when pointing out issues."""

    review = await call_deepseek(prompt, system, model="deepseek-chat", temperature=0.2)
    
    # Parse review
    approved = "DECISION: APPROVED" in review
    
    # Extract issues
    issues = []
    for line in review.split('\n'):
        stripped = line.strip()
        if stripped.startswith('-') and any(sev in stripped for sev in ['CRITICAL', 'HIGH', 'MEDIUM', 'LOW']):
            issues.append(stripped)
    
    # Save review
    with open(f"outputs/03_review_v{state['iteration']}.md", "w") as f:
        f.write(review)
    
    status = "✅ APPROVED" if approved else "❌ NEEDS CHANGES"
    print(f"📊 Review Status: {status}")
    
    if issues:
        print(f"🔍 Found {len(issues)} issue(s):")
        for i, issue in enumerate(issues[:5], 1):  # Show first 5
            print(f"   {i}. {issue[:80]}...")
    
    print(f"📄 Saved: outputs/03_review_v{state['iteration']}.md")
    
    return {
        "review": review,
        "approved": approved,
        "review_feedback": issues if not approved else []
    }


async def test_agent(state: AgentState) -> dict:
    """Agent 4: Generate comprehensive tests"""
    print("\n" + "="*70)
    print("🧪 AGENT 4: Generating Tests")
    print("="*70)
    
    prompt = f"""
Write comprehensive tests for this code.

CODE:
{state['code']}

SPECIFICATION (for context):
{state['spec']}

REQUIRED TEST COVERAGE:
1. ✅ Happy path - Normal, valid usage
2. ❌ Error cases - Invalid inputs, missing data, malformed requests
3. 🎯 Edge cases - Boundary values, empty inputs, very large inputs
4. 🔒 Security - If applicable (auth, injection, etc.)

Choose appropriate testing framework:
- Python → pytest
- JavaScript/TypeScript → Jest or Vitest
- Other → appropriate framework

Requirements:
- Write complete, runnable test code
- Use mocking for external dependencies (databases, APIs, etc.)
- Each test should be independent
- Clear, descriptive test names
- Include setup/teardown if needed

Format:
```language
[complete test code]
```

Then list what you tested.
"""

    system = """You are a senior test engineer.
You write thorough test suites that catch edge cases.
Your tests are clear, independent, and comprehensive.
You mock external dependencies properly."""

    tests = await call_deepseek(prompt, system, model="deepseek-coder", temperature=0.3)
    
    with open("outputs/04_tests.md", "w") as f:
        f.write(tests)
    
    print(f"✅ Tests generated ({len(tests)} chars)")
    print(f"📄 Saved: outputs/04_tests.md")
    
    return {"tests": tests}

# =============================================================================
# WORKFLOW LOGIC
# =============================================================================

def should_continue_after_review(state: AgentState) -> str:
    """Decide next step after code review"""
    if state["approved"]:
        print("\n✅ Code approved! Proceeding to test generation...")
        return "test"
    elif state["iteration"] >= 3:
        print(f"\n⚠️  Max iterations ({state['iteration']}) reached.")
        print("Proceeding to tests anyway (may need manual fixes).")
        return "test"
    else:
        print(f"\n🔄 Sending back to coder (iteration {state['iteration']}/3)")
        return "coder"


def create_workflow():
    """Build the LangGraph workflow"""
    workflow = StateGraph(AgentState)
    
    # Add agent nodes
    workflow.add_node("spec", spec_agent)
    workflow.add_node("coder", coder_agent)
    workflow.add_node("reviewer", reviewer_agent)
    workflow.add_node("test", test_agent)
    
    # Define flow
    workflow.set_entry_point("spec")
    workflow.add_edge("spec", "coder")
    workflow.add_edge("coder", "reviewer")
    
    # Conditional routing after review
    workflow.add_conditional_edges(
        "reviewer",
        should_continue_after_review,
        {
            "coder": "coder",    # Loop back
            "test": "test"       # Move forward
        }
    )
    
    workflow.add_edge("test", END)
    
    return workflow.compile()

# =============================================================================
# MAIN RUNNER
# =============================================================================

async def run_pipeline(feature_request: str):
    """Execute the full agent pipeline"""
    print("\n" + "="*70)
    print("🚀 STARTING AGENT PIPELINE")
    print("="*70)
    print(f"\n📋 Feature Request:\n{feature_request}\n")
    
    # Create workflow
    app = create_workflow()
    
    # Initial state
    initial_state = {
        "feature_request": feature_request,
        "spec": "",
        "code": "",
        "tests": "",
        "review": "",
        "review_feedback": [],
        "approved": False,
        "iteration": 0
    }
    
    # Run it
    try:
        final_state = await app.ainvoke(initial_state)
        
        # Summary
        print("\n" + "="*70)
        print("🎉 PIPELINE COMPLETE")
        print("="*70)
        print(f"\n📊 Summary:")
        print(f"   Spec:    {len(final_state['spec']):,} characters")
        print(f"   Code:    {len(final_state['code']):,} characters")
        print(f"   Tests:   {len(final_state['tests']):,} characters")
        print(f"   Status:  {'✅ Approved' if final_state['approved'] else '⚠️  Needs review'}")
        print(f"   Rounds:  {final_state['iteration']} code iteration(s)")
        print(f"\n📁 All outputs saved in: outputs/")
        print("="*70 + "\n")
        
        return final_state
        
    except Exception as e:
        print(f"\n❌ Pipeline failed: {e}")
        raise


def main():
    """Entry point"""
    
    # Define your feature request here
    feature_request = """
    Create a user authentication system with the following features:
    
    - User registration with email and password
    - Password must be at least 8 characters with 1 number and 1 special character
    - Email validation (proper format)
    - Secure password hashing (bcrypt or similar)
    - Login functionality that returns a JWT token
    - Token expiration after 24 hours
    - Rate limiting: max 5 login attempts per minute per IP
    - Proper error messages for invalid credentials, weak passwords, etc.
    """
    
    # Run the pipeline
    asyncio.run(run_pipeline(feature_request))


if __name__ == "__main__":
    main()