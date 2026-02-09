# LLM Agent Pipeline

A powerful, Tmux-integrated multi-agent coding pipeline powered by LangGraph and DeepSeek.

![Pipeline Architecture](https://mermaid.ink/img/pako:eNpVkMFOwzAQRH9l5XMq8QdwQ4CIW4XUChV4WLyJ10S2E68ToCr_jrOCXPayR2_2zYzW0JkGwy9G18bJ4L3RCO-dK2g_nJ0gOX84QvL6conk7OIEycnZAZL9my0k-xdbSNZvt5Csv2whWb_ZQLJ6vYFk9WoNyfLFGpLliyUkyxdLSJYvl5Asny8hWT5fQLJ8Po9k-Xweyfx5Hsn8eR7J_Hkeyfx5Hsn8eR7J_PkckvnzOSTz53NI5s_nkMyfzyGZP59DMn8-h2T-fA7J_PkckvnzOSTz53NI5s_nkMyfzyGZP59D8j_zOSSPP_8g-ffzD5L_Pv8g-e_zD5J_P_8g-e_zD5J_P_8g-e_zD5L_Pv8g-e_zD5L_Pv8g-bfzD5L_Ov8g-bfzD5L_Ov8g-bfzD5L_Ov8g-bfzD5L_Ov8g-bfzD5L_Ov8g-a_zD5L_Ov8g-a_zD5L_Pv8g-e_zD5L_Pv8g-e_zD5L_Pv8g-e_zD5L_Pv8g-e_zD5L_Pv8g-e_zD5L_Pv8g-e_zD5L_Pv8g-e_zD5L_Pv8g-e_zD5L_Pv8?type=jpg)

## 🚀 Features

- **4 Specialized Agents**:
  - 📝 **Spec Agent**: Creates detailed technical specifications
  - 💻 **Coder Agent**: Writes production-ready code based on specs
  - 🔍 **Reviewer Agent**: Reviews code for bugs, security, and best practices
  - 🧪 **Test Agent**: Generates comprehensive test suites
- **Tmux Integration**: View all 4 agents working in parallel in a 2x2 grid
- **Durable Context Memory**: Inject read-only project context (architecture, conventions) into every prompt
- **Portable Configuration**: Define agent rules in `AGENT_RULES.md` for project-specific behavior

## 🛠️ Usage

### 1. Setup

Ensure you have `tmux` installed (macOS/Linux).

```bash
# Clone the repo (or copy .agent/ to your project)
git clone ...

# Set your API key
echo "DEEPSEEK_API_KEY=your_key_here" > .env
```

### 2. Configuration

The pipeline adapts to YOUR project through two mechanisms:

**A. Agent Rules (`AGENT_RULES.md`)**
Defines how agents should behave (coding style, frameworks, etc.). 
If missing, the script will prompt you to create a template.

**B. Durable Memory (`.agent/memory/`)**
Read-only context injected into every agent's prompt.
- `.agent/memory/project.md` - Architecture overview
- `.agent/memory/conventions.md` - Coding standards
- `.agent/memory/constraints.md` - Non-negotiable rules

### 3. Run Pipeline

```bash
./run_tmux.sh
```

This will:
1. Create a virtual environment & install dependencies
2. Launch a new Tmux session with 4 panes
3. Run the pipeline

## 🧠 Architecture

The system uses [LangGraph](https://github.com/langchain-ai/langgraph) to orchestrate a stateful workflow:

1. **Spec Node**: Analyzes request -> Generates Spec
2. **Coder Node**: Spec -> Generates Code
3. **Reviewer Node**: Code -> Reviews -> Approved?
   - ✅ **Yes**: Proceed to Test
   - ❌ **No**: Feedback -> Back to Coder (Loop)
4. **Test Node**: Code + Spec -> Generates Tests

## 📂 Outputs

All generated artifacts are saved in `outputs/`:
- `01_spec.md`
- `02_code_v{n}.md`
- `03_review_v{n}.md`
- `04_tests.md`
