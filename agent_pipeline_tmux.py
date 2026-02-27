import httpx
import asyncio
import os
import subprocess
from dotenv import load_dotenv
from langgraph.graph import StateGraph, END
from typing import TypedDict, List, Annotated
import operator

load_dotenv()
DEEPSEEK_KEY = os.getenv("DEEPSEEK_API_KEY")

# =============================================================================
# TMUX SESSION CONFIGURATION
# =============================================================================

TMUX_SESSION_NAME = "ai-pipeline"

# Pane assignments (2x2 grid)
PANE_SPEC = "0"      # Top-left
PANE_CODER = "1"     # Top-right
PANE_REVIEWER = "2"  # Bottom-left
PANE_TEST = "3"      # Bottom-right

# =============================================================================
# AGENT RULES CONFIGURATION
# =============================================================================

# Expected rules file in project root
AGENT_RULES_FILE = "AGENT_RULES.md"

# Default template for AGENT_RULES.md
DEFAULT_AGENT_RULES_TEMPLATE = '''# Agent Pipeline Rules

This file configures the AI agent pipeline for your project.

## Project Context

**Language**: Python
**Framework**: (specify your framework, e.g., FastAPI, Django, React, Next.js)
**Style Guide**: Follow PEP 8 for Python, or specify your style guide

## Coder Agent Rules

- Write production-ready Python code
- Use type hints for all function signatures
- Include docstrings for all public functions and classes
- Follow the existing project structure and patterns
- Use dependency injection where appropriate
- NO placeholder code or TODOs

## Reviewer Agent Rules

- Check for security vulnerabilities (SQL injection, XSS, etc.)
- Verify error handling is comprehensive
- Ensure code follows project conventions
- Check for performance issues

## Test Agent Rules

- Use pytest as the testing framework
- Mock all external dependencies (databases, APIs)
- Include edge case tests
- Follow AAA pattern (Arrange, Act, Assert)
'''


def load_agent_rules() -> dict:
    """
    Load agent rules from AGENT_RULES.md in the current directory.
    Returns a dict with parsed rules for each agent.
    """
    rules_path = os.path.join(os.getcwd(), AGENT_RULES_FILE)
    
    if not os.path.exists(rules_path):
        return None
    
    with open(rules_path, 'r') as f:
        content = f.read()
    
    # Parse the markdown into sections
    rules = {
        'raw': content,
        'project_context': '',
        'coder_rules': '',
        'reviewer_rules': '',
        'test_rules': '',
    }
    
    # Extract sections by headers
    sections = content.split('## ')
    for section in sections:
        section_lower = section.lower()
        if section_lower.startswith('project context'):
            rules['project_context'] = section.split('\n', 1)[1].strip() if '\n' in section else ''
        elif section_lower.startswith('coder agent'):
            rules['coder_rules'] = section.split('\n', 1)[1].strip() if '\n' in section else ''
        elif section_lower.startswith('reviewer agent'):
            rules['reviewer_rules'] = section.split('\n', 1)[1].strip() if '\n' in section else ''
        elif section_lower.startswith('test agent'):
            rules['test_rules'] = section.split('\n', 1)[1].strip() if '\n' in section else ''
    
    return rules


def create_rules_template():
    """Create a template AGENT_RULES.md file"""
    rules_path = os.path.join(os.getcwd(), AGENT_RULES_FILE)
    with open(rules_path, 'w') as f:
        f.write(DEFAULT_AGENT_RULES_TEMPLATE)
    return rules_path


def ensure_agent_rules() -> dict:
    """
    Ensure agent rules exist. If not, prompt user to create them.
    Returns the loaded rules.
    """
    rules = load_agent_rules()
    
    if rules is None:
        print("\n" + "="*70)
        print("⚠️  AGENT RULES NOT FOUND")
        print("="*70)
        print(f"\nNo {AGENT_RULES_FILE} found in: {os.getcwd()}")
        print("\nThis file tells the agents how to write code for YOUR project.")
        print("Without it, agents will use generic defaults.\n")
        
        response = input("Create template AGENT_RULES.md? [Y/n]: ").strip().lower()
        
        if response in ('', 'y', 'yes'):
            path = create_rules_template()
            print(f"\n✅ Created: {path}")
            print("\n📝 Please edit this file to match your project, then run again.")
            print("   - Specify your language and framework")
            print("   - Add project-specific coding conventions")
            print("   - Define testing requirements\n")
            exit(0)
        else:
            print("\n⚠️  Continuing with default (generic) agent rules...\n")
            # Return empty rules - agents will use defaults
            return {
                'raw': '',
                'project_context': '',
                'coder_rules': '',
                'reviewer_rules': '',
                'test_rules': '',
            }
    
    print(f"✅ Loaded agent rules from: {AGENT_RULES_FILE}")
    return rules


# =============================================================================
# DURABLE CONTEXT MEMORY (Read-Only)
# =============================================================================

# Memory directory relative to current working directory
MEMORY_DIR = ".agent/memory"

# Supported memory files
MEMORY_FILES = {
    "project": "project.md",
    "conventions": "conventions.md",
    "constraints": "constraints.md",
}


class DurableMemory:
    """
    Read-only durable context memory.
    Loaded once per run, injected into agent prompts.
    """
    __slots__ = ('_project', '_conventions', '_constraints', '_loaded_files')
    
    def __init__(self):
        self._project = ""
        self._conventions = ""
        self._constraints = ""
        self._loaded_files = []
    
    @property
    def project(self) -> str:
        return self._project
    
    @property
    def conventions(self) -> str:
        return self._conventions
    
    @property
    def constraints(self) -> str:
        return self._constraints
    
    @property
    def loaded_files(self) -> list:
        return self._loaded_files.copy()
    
    def __setattr__(self, name, value):
        if name.startswith('_'):
            object.__setattr__(self, name, value)
        else:
            raise AttributeError("DurableMemory is read-only")


def load_durable_memory() -> DurableMemory:
    """
    Load durable context memory from .agent/memory/ directory.
    Missing files are allowed and will be empty.
    Invalid encoding causes hard failure.
    """
    memory = DurableMemory()
    memory_path = os.path.join(os.getcwd(), MEMORY_DIR)
    
    print("\n" + "="*70)
    print("📚 LOADING DURABLE CONTEXT MEMORY")
    print("="*70)
    
    if not os.path.exists(memory_path):
        print(f"⚠️  Memory directory not found: {MEMORY_DIR}")
        print("   Continuing without durable context memory.")
        return memory
    
    for key, filename in MEMORY_FILES.items():
        filepath = os.path.join(memory_path, filename)
        
        if os.path.exists(filepath):
            try:
                with open(filepath, 'r', encoding='utf-8') as f:
                    content = f.read()
                object.__setattr__(memory, f'_{key}', content)
                memory._loaded_files.append(filename)
                print(f"✅ Loaded: {filename} ({len(content):,} chars)")
            except UnicodeDecodeError as e:
                print(f"❌ FATAL: Invalid encoding in {filename}")
                raise RuntimeError(f"Invalid encoding in {filepath}: {e}")
        else:
            print(f"⚪ Not found: {filename} (optional)")
    
    if memory._loaded_files:
        print(f"\n📚 Durable memory loaded: {len(memory._loaded_files)} file(s)")
    else:
        print("\n⚠️  No memory files loaded.")
    
    return memory


# Memory safety line for all agent system prompts
MEMORY_SAFETY_LINE = """You have no memory beyond the current execution state.
Only use provided artifacts and durable project context."""


# =============================================================================
# TMUX HELPER FUNCTIONS
# =============================================================================

def send_to_pane(pane_id: str, message: str):
    """Send message to specific tmux pane"""
    # Escape single quotes for shell safety
    escaped_message = message.replace("'", "'\\''")
    subprocess.run([
        "tmux", "send-keys", "-t", f"{TMUX_SESSION_NAME}:0.{pane_id}",
        f"echo '{escaped_message}'",
        "C-m"
    ], stderr=subprocess.DEVNULL, stdout=subprocess.DEVNULL)


def clear_pane(pane_id: str):
    """Clear a tmux pane"""
    subprocess.run([
        "tmux", "send-keys", "-t", f"{TMUX_SESSION_NAME}:0.{pane_id}",
        "clear",
        "C-m"
    ], stderr=subprocess.DEVNULL, stdout=subprocess.DEVNULL)


def setup_tmux_session():
    """Create tmux session with 2x2 pane layout"""
    # Kill existing session if it exists
    subprocess.run(
        ["tmux", "kill-session", "-t", TMUX_SESSION_NAME], 
        stderr=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL
    )
    
    # Create new session (detached)
    subprocess.run(["tmux", "new-session", "-d", "-s", TMUX_SESSION_NAME])
    
    # Split into 2x2 grid:
    # First split horizontally (creates pane 0 left, pane 1 right)
    subprocess.run(["tmux", "split-window", "-h", "-t", f"{TMUX_SESSION_NAME}:0"])
    # Split pane 0 vertically (creates pane 2 below pane 0)
    subprocess.run(["tmux", "split-window", "-v", "-t", f"{TMUX_SESSION_NAME}:0.0"])
    # Split pane 1 vertically (creates pane 3 below pane 1)
    subprocess.run(["tmux", "split-window", "-v", "-t", f"{TMUX_SESSION_NAME}:0.1"])
    
    # Use tiled layout for even distribution
    subprocess.run(["tmux", "select-layout", "-t", TMUX_SESSION_NAME, "tiled"])
    
    # Give panes a moment to initialize
    import time
    time.sleep(0.5)
    
    # Set pane titles and initial headers
    for pane_id, name in [
        (PANE_SPEC, "📝 SPEC AGENT"),
        (PANE_CODER, "💻 CODER AGENT"),
        (PANE_REVIEWER, "🔍 REVIEWER AGENT"),
        (PANE_TEST, "🧪 TEST AGENT"),
    ]:
        clear_pane(pane_id)
        send_to_pane(pane_id, f"{'='*50}")
        send_to_pane(pane_id, f"  {name}")
        send_to_pane(pane_id, f"{'='*50}")
        send_to_pane(pane_id, "Waiting for pipeline to start...")
    
    print(f"✅ Created tmux session: {TMUX_SESSION_NAME}")
    print(f"   Layout: 2x2 grid (Spec | Coder / Reviewer | Test)")
    print(f"   Attach with: tmux attach-session -t {TMUX_SESSION_NAME}")
    
    return TMUX_SESSION_NAME


def show_preview(pane_id: str, content: str, max_chars: int = 500):
    """Show a preview of content in a pane"""
    if len(content) > max_chars:
        preview = content[:max_chars] + "..."
    else:
        preview = content
    
    # Split into lines and send each
    lines = preview.split('\n')
    send_to_pane(pane_id, "")
    send_to_pane(pane_id, "--- Preview ---")
    for line in lines[:15]:  # Max 15 lines
        escaped_line = line.replace("'", "'\\''")
        send_to_pane(pane_id, escaped_line)


# =============================================================================
# STATE DEFINITION
# =============================================================================

class AgentState(TypedDict):
    """Shared state between all agents"""
    feature_request: str
    agent_rules: dict  # Loaded from AGENT_RULES.md
    durable_memory: DurableMemory  # Read-only context from .agent/memory/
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
    temperature: float = 0.7,
    pane_id: str = None  # For progress updates
) -> str:
    """
    Call DeepSeek API
    
    Args:
        prompt: The user prompt
        system: System prompt (role definition)
        model: deepseek-chat or deepseek-coder
        temperature: 0.0-1.0 (lower = more focused)
        pane_id: If provided, send progress updates to this pane
    """
    if pane_id:
        send_to_pane(pane_id, f"🔄 Calling DeepSeek API ({model})...")
    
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
                error_msg = f"API error: {response.status_code}"
                if pane_id:
                    send_to_pane(pane_id, f"❌ {error_msg}")
                raise Exception(f"{error_msg} - {response.text}")
            
            if pane_id:
                send_to_pane(pane_id, "✅ API response received")
            
            return response.json()["choices"][0]["message"]["content"]
            
        except httpx.TimeoutException:
            if pane_id:
                send_to_pane(pane_id, "⏱️ Request timed out. Retrying...")
            await asyncio.sleep(2)
            return await call_deepseek(prompt, system, model, temperature, pane_id)
        except Exception as e:
            if pane_id:
                send_to_pane(pane_id, f"❌ API call failed: {str(e)[:50]}")
            raise


# =============================================================================
# AGENTS (with tmux output)
# =============================================================================

async def spec_agent(state: AgentState) -> dict:
    """Agent 1: Write technical specification"""
    pane_id = PANE_SPEC
    memory = state.get('durable_memory')
    
    clear_pane(pane_id)
    send_to_pane(pane_id, "="*50)
    send_to_pane(pane_id, "📝 SPEC AGENT - Active")
    send_to_pane(pane_id, "="*50)
    send_to_pane(pane_id, "")
    send_to_pane(pane_id, "📋 Creating technical specification...")
    send_to_pane(pane_id, f"Feature: {state['feature_request'][:100]}...")
    
    # Build memory context section
    memory_context = ""
    if memory and memory.project:
        memory_context += f"\n## PROJECT CONTEXT (from memory):\n{memory.project}\n"
    if memory and memory.constraints:
        memory_context += f"\n## CONSTRAINTS (from memory):\n{memory.constraints}\n"
    
    prompt = f"""
Create a detailed technical specification for:

{state['feature_request']}
{memory_context}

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

    system = f"""You are a senior technical specification writer.
You write clear, unambiguous specs that require no follow-up questions.
You think about edge cases and error scenarios upfront.

{MEMORY_SAFETY_LINE}"""

    spec = await call_deepseek(prompt, system, model="deepseek-chat", temperature=0.3, pane_id=pane_id)
    
    # Save output
    os.makedirs("outputs", exist_ok=True)
    with open("outputs/01_spec.md", "w") as f:
        f.write(spec)
    
    send_to_pane(pane_id, "")
    send_to_pane(pane_id, f"✅ Specification created ({len(spec):,} chars)")
    send_to_pane(pane_id, f"📄 Saved: outputs/01_spec.md")
    
    # Show preview
    show_preview(pane_id, spec)
    
    # Also print to main terminal
    print(f"📝 SPEC AGENT: Spec created ({len(spec)} chars)")
    
    return {"spec": spec}


async def coder_agent(state: AgentState) -> dict:
    """Agent 2: Write implementation code"""
    pane_id = PANE_CODER
    iteration = state['iteration'] + 1
    memory = state.get('durable_memory')
    
    clear_pane(pane_id)
    send_to_pane(pane_id, "="*50)
    send_to_pane(pane_id, f"💻 CODER AGENT - Iteration {iteration}")
    send_to_pane(pane_id, "="*50)
    send_to_pane(pane_id, "")
    send_to_pane(pane_id, "🔨 Writing implementation code...")
    
    # Show feedback if any
    if state.get('review_feedback'):
        send_to_pane(pane_id, "")
        send_to_pane(pane_id, "⚠️ Addressing review feedback:")
        for feedback in state['review_feedback'][:3]:
            send_to_pane(pane_id, f"  • {feedback[:60]}...")
    
    # Build feedback section
    feedback_section = ""
    if state.get('review_feedback'):
        feedback_section = f"""
⚠️ PREVIOUS REVIEW FEEDBACK - ADDRESS THESE ISSUES:
{chr(10).join(state['review_feedback'])}

"""
    
    # Get project-specific rules
    rules = state.get('agent_rules', {})
    project_context = rules.get('project_context', '')
    coder_rules = rules.get('coder_rules', '')
    
    # Build memory context section
    memory_context = ""
    if memory and memory.project:
        memory_context += f"\n## PROJECT ARCHITECTURE (from memory):\n{memory.project}\n"
    if memory and memory.conventions:
        memory_context += f"\n## CODING CONVENTIONS (from memory):\n{memory.conventions}\n"
    if memory and memory.constraints:
        memory_context += f"\n## CONSTRAINTS (from memory):\n{memory.constraints}\n"
    
    # Build requirements section from rules or use defaults
    if coder_rules:
        requirements_section = f"""PROJECT CONTEXT:
{project_context}

CODING RULES (from AGENT_RULES.md):
{coder_rules}
{memory_context}
"""
    else:
        requirements_section = f"""REQUIREMENTS:
1. Write complete, production-ready code
2. Include ALL imports and dependencies
3. Add comprehensive error handling (try/catch, validation, etc.)
4. Add docstrings/comments explaining complex logic
5. NO placeholders like "// TODO" or "// ... rest"
6. Make it actually runnable
{memory_context}
"""
    
    prompt = f"""
Implement this specification:

{state['spec']}

{feedback_section}

{requirements_section}

Format:
```
[your complete code here]
```

Then briefly explain your implementation approach.
"""

    system = f"""You are a senior software engineer with 10+ years experience.
You write clean, maintainable, production-ready code.
You handle edge cases and errors properly.
You NEVER use placeholders or incomplete code.

{MEMORY_SAFETY_LINE}"""

    code = await call_deepseek(
        prompt, 
        system, 
        model="deepseek-coder",
        temperature=0.3,
        pane_id=pane_id
    )
    
    with open(f"outputs/02_code_v{iteration}.md", "w") as f:
        f.write(code)
    
    send_to_pane(pane_id, "")
    send_to_pane(pane_id, f"✅ Code written ({len(code):,} chars)")
    send_to_pane(pane_id, f"📄 Saved: outputs/02_code_v{iteration}.md")
    
    # Show preview
    show_preview(pane_id, code)
    
    # Also print to main terminal
    print(f"💻 CODER AGENT: Code written v{iteration} ({len(code)} chars)")
    
    return {"code": code, "iteration": iteration}


async def reviewer_agent(state: AgentState) -> dict:
    """Agent 3: Review code for bugs and issues"""
    pane_id = PANE_REVIEWER
    memory = state.get('durable_memory')
    
    clear_pane(pane_id)
    send_to_pane(pane_id, "="*50)
    send_to_pane(pane_id, f"🔍 REVIEWER AGENT - Reviewing v{state['iteration']}")
    send_to_pane(pane_id, "="*50)
    send_to_pane(pane_id, "")
    send_to_pane(pane_id, "🔍 Performing code review...")
    send_to_pane(pane_id, f"Code size: {len(state['code']):,} chars")
    
    # Get project-specific rules
    rules = state.get('agent_rules', {})
    reviewer_rules = rules.get('reviewer_rules', '')
    
    # Build memory context section
    memory_context = ""
    if memory and memory.constraints:
        memory_context += f"\n## CONSTRAINTS (from memory):\n{memory.constraints}\n"
    if memory and memory.conventions:
        memory_context += f"\n## CODING CONVENTIONS (from memory):\n{memory.conventions}\n"
    
    # Build review checklist from rules or use defaults
    if reviewer_rules:
        checklist_section = f"""REVIEW RULES (from AGENT_RULES.md):
{reviewer_rules}
{memory_context}
"""
    else:
        checklist_section = f"""Review checklist:
✅ CORRECTNESS - Does it fully implement the spec?
🔒 SECURITY - Any vulnerabilities? (SQL injection, XSS, hardcoded secrets, etc.)
🐛 BUGS - Logic errors? Edge cases not handled?
⚡ PERFORMANCE - Obvious inefficiencies? (N+1 queries, unnecessary loops)
📖 READABILITY - Is it maintainable? Comments where needed?
{memory_context}
"""
    
    prompt = f"""
Perform a thorough code review.

SPECIFICATION:
{state['spec']}

CODE TO REVIEW:
{state['code']}

{checklist_section}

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

    system = f"""You are a meticulous senior code reviewer.
You catch security holes, logic bugs, and design issues.
You are specific and actionable in your feedback.
You reference specific lines/sections when pointing out issues.

{MEMORY_SAFETY_LINE}"""

    review = await call_deepseek(prompt, system, model="deepseek-chat", temperature=0.2, pane_id=pane_id)
    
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
    
    send_to_pane(pane_id, "")
    status_emoji = "✅" if approved else "❌"
    status_text = "APPROVED" if approved else "NEEDS CHANGES"
    send_to_pane(pane_id, f"{status_emoji} Review Status: {status_text}")
    
    if issues:
        send_to_pane(pane_id, f"🔍 Found {len(issues)} issue(s):")
        for i, issue in enumerate(issues[:5], 1):
            send_to_pane(pane_id, f"   {i}. {issue[:70]}...")
    
    send_to_pane(pane_id, f"📄 Saved: outputs/03_review_v{state['iteration']}.md")
    
    # Show preview
    show_preview(pane_id, review)
    
    # Also print to main terminal
    print(f"🔍 REVIEWER AGENT: {status_text} ({len(issues)} issues)")
    
    return {
        "review": review,
        "approved": approved,
        "review_feedback": issues if not approved else []
    }


async def test_agent(state: AgentState) -> dict:
    """Agent 4: Generate comprehensive tests"""
    pane_id = PANE_TEST
    memory = state.get('durable_memory')
    
    clear_pane(pane_id)
    send_to_pane(pane_id, "="*50)
    send_to_pane(pane_id, "🧪 TEST AGENT - Active")
    send_to_pane(pane_id, "="*50)
    send_to_pane(pane_id, "")
    send_to_pane(pane_id, "🧪 Generating comprehensive tests...")
    send_to_pane(pane_id, f"Testing code: {len(state['code']):,} chars")
    
    # Get project-specific rules
    rules = state.get('agent_rules', {})
    project_context = rules.get('project_context', '')
    test_rules = rules.get('test_rules', '')
    
    # Build memory context section
    memory_context = ""
    if memory and memory.conventions:
        memory_context += f"\n## CODING CONVENTIONS (from memory):\n{memory.conventions}\n"
    if memory and memory.constraints:
        memory_context += f"\n## CONSTRAINTS (from memory):\n{memory.constraints}\n"
    
    # Build test requirements from rules or use defaults
    if test_rules:
        requirements_section = f"""PROJECT CONTEXT:
{project_context}

TEST RULES (from AGENT_RULES.md):
{test_rules}
{memory_context}
"""
    else:
        requirements_section = f"""REQUIRED TEST COVERAGE:
1. ✅ Happy path - Normal, valid usage
2. ❌ Error cases - Invalid inputs, missing data, malformed requests
3. 🎯 Edge cases - Boundary values, empty inputs, very large inputs
4. 🔒 Security - If applicable (auth, injection, etc.)

Requirements:
- Write complete, runnable test code
- Use mocking for external dependencies (databases, APIs, etc.)
- Each test should be independent
- Clear, descriptive test names
- Include setup/teardown if needed
{memory_context}
"""
    
    prompt = f"""
Write comprehensive tests for this code.

CODE:
{state['code']}

SPECIFICATION (for context):
{state['spec']}

{requirements_section}

Format:
```
[complete test code]
```

Then list what you tested.
"""

    system = f"""You are a senior test engineer.
You write thorough test suites that catch edge cases.
Your tests are clear, independent, and comprehensive.
You mock external dependencies properly.

{MEMORY_SAFETY_LINE}"""

    tests = await call_deepseek(prompt, system, model="deepseek-coder", temperature=0.3, pane_id=pane_id)
    
    with open("outputs/04_tests.md", "w") as f:
        f.write(tests)
    
    send_to_pane(pane_id, "")
    send_to_pane(pane_id, f"✅ Tests generated ({len(tests):,} chars)")
    send_to_pane(pane_id, f"📄 Saved: outputs/04_tests.md")
    
    # Show preview
    show_preview(pane_id, tests)
    
    # Also print to main terminal
    print(f"🧪 TEST AGENT: Tests generated ({len(tests)} chars)")
    
    return {"tests": tests}


# =============================================================================
# WORKFLOW LOGIC
# =============================================================================

def should_continue_after_review(state: AgentState) -> str:
    """Decide next step after code review"""
    if state["approved"]:
        send_to_pane(PANE_REVIEWER, "")
        send_to_pane(PANE_REVIEWER, "✅ Code approved! Moving to test generation...")
        return "test"
    elif state["iteration"] >= 3:
        send_to_pane(PANE_REVIEWER, "")
        send_to_pane(PANE_REVIEWER, f"⚠️ Max iterations ({state['iteration']}) reached.")
        send_to_pane(PANE_REVIEWER, "Proceeding to tests (may need manual fixes).")
        return "test"
    else:
        send_to_pane(PANE_REVIEWER, "")
        send_to_pane(PANE_REVIEWER, f"🔄 Sending back to coder (iteration {state['iteration']}/3)")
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

async def run_pipeline(feature_request: str, agent_rules: dict = None):
    """Execute the full agent pipeline with tmux output"""
    
    # Load agent rules if not provided
    if agent_rules is None:
        agent_rules = ensure_agent_rules()
    
    # Load durable context memory (read-only, loaded once)
    durable_memory = load_durable_memory()
    
    # Setup tmux session
    print("\n" + "="*70)
    print("🚀 SETTING UP TMUX SESSION")
    print("="*70)
    setup_tmux_session()
    
    print("\n" + "="*70)
    print("🚀 STARTING AGENT PIPELINE")
    print("="*70)
    print(f"\n📋 Feature Request:\n{feature_request}\n")
    
    # Broadcast to all panes
    for pane_id in [PANE_SPEC, PANE_CODER, PANE_REVIEWER, PANE_TEST]:
        send_to_pane(pane_id, "")
        send_to_pane(pane_id, "🚀 Pipeline started!")
    
    # Create workflow
    app = create_workflow()
    
    # Initial state
    initial_state = {
        "feature_request": feature_request,
        "agent_rules": agent_rules,
        "durable_memory": durable_memory,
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
        
        # Summary to all panes
        summary_lines = [
            "",
            "="*40,
            "🎉 PIPELINE COMPLETE",
            "="*40,
            f"Spec:   {len(final_state['spec']):,} chars",
            f"Code:   {len(final_state['code']):,} chars",
            f"Tests:  {len(final_state['tests']):,} chars",
            f"Status: {'✅ Approved' if final_state['approved'] else '⚠️ Needs review'}",
            f"Rounds: {final_state['iteration']} iteration(s)",
        ]
        
        for pane_id in [PANE_SPEC, PANE_CODER, PANE_REVIEWER, PANE_TEST]:
            for line in summary_lines:
                send_to_pane(pane_id, line)
        
        # Summary to main terminal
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
        error_msg = f"❌ Pipeline failed: {str(e)[:100]}"
        for pane_id in [PANE_SPEC, PANE_CODER, PANE_REVIEWER, PANE_TEST]:
            send_to_pane(pane_id, error_msg)
        print(f"\n{error_msg}")
        raise


def main():
    """Entry point"""
    
    # Prompt user for feature request
    print("\n" + "="*70)
    print("🚀 AI AGENT PIPELINE")
    print("="*70)
    print("\nDescribe the feature you want to build.")
    print("(Enter your request, then press Enter twice to submit)\n")
    
    lines = []
    while True:
        try:
            line = input()
        except EOFError:
            break
        if line == "" and lines and lines[-1] == "":
            break
        lines.append(line)
    
    feature_request = "\n".join(lines).strip()
    
    if not feature_request:
        print("❌ No feature request provided. Exiting.")
        return
    
    print(f"\n📋 Feature request received ({len(feature_request)} chars)")
    print("="*70)
    
    # Run the pipeline
    asyncio.run(run_pipeline(feature_request))
    
    # Keep session info available
    print(f"\n💡 Tmux session '{TMUX_SESSION_NAME}' is still running.")
    print(f"   Attach: tmux attach-session -t {TMUX_SESSION_NAME}")
    print(f"   Kill:   tmux kill-session -t {TMUX_SESSION_NAME}")


if __name__ == "__main__":
    main()
