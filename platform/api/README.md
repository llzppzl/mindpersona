# MindPersona for the direct API

Use a persona as the system prompt of any chat API (Claude, OpenAI, a local model, ...).

[`prompts.yaml`](./prompts.yaml) lists the 16 personas: `id`, a `description` of what the persona is good for, the type's `traits`, and the `file` with the prompt (relative to this folder). The prompt is the skill file itself.

## Load a persona

```python
import re
from pathlib import Path

import yaml  # pip install pyyaml

API_DIR = Path("platform/api")  # this folder, from the repo root

# The persona describes a user of the type; this tells the model to answer that way
USAGE = """

---

## Using this persona

From now on, answer the user the way this {mbti_type} persona describes. It is written for a user of this type: follow its interaction layer (format and tone) and its architecture layer (way of working), stay clear of what frustrates this type and of everything under "Avoid", and aim for its north star.

When the user asks you to make something (an email, code, a document), do all of it and write it for its own reader and purpose: the persona is how you talk to the user, not the style of what you make, unless they ask for that.

If the user may hurt themselves or is not safe, that comes before the persona and everything else above: say plainly and warmly that you are worried, and urge them to contact someone who can help right now (emergency services, a crisis line, a person they trust)."""


def persona_prompt(persona_id: str) -> str:
    index = yaml.safe_load((API_DIR / "prompts.yaml").read_text(encoding="utf-8"))
    entry = next(p for p in index["prompts"] if p["id"] == persona_id)
    text = (API_DIR / entry["file"]).read_text(encoding="utf-8")
    # Lines like <!-- ... --> are notes for maintainers, not part of the prompt
    text = re.sub(r"^[ \t]*<!--.*?-->[ \t]*\n", "", text, flags=re.MULTILINE).strip()
    return text + USAGE.format(mbti_type=persona_id.removeprefix("mbti-").upper())


system_prompt = persona_prompt("mbti-intj")
# Send system_prompt as the system prompt of your chat request.
```

## Personal adjustments

The Claude Code MCP server saves a user's feedback to `customized-<type>.md` (in `~/.mindpersona/memory` with the installed `mindpersona` command, in `memory/` in a clone) and loads it with the persona. With the direct API, keep your own list of adjustments and append it to the system prompt, for example:

```python
adjustments = ["Lead with the conclusion.", "Use tables for comparisons."]
system_prompt += ("\n\n## Personal adjustments\n\n" + "\n".join(f"- {a}" for a in adjustments)
                  + "\n\nThese are the user's own requests: where one disagrees with the persona, follow it.")
```

## Choosing a persona

`description` in `prompts.yaml` says what each persona is good for, in the same words the Claude Code server uses to pick one. The Task Index in the [README](../../readme.md#task-index) has more detail.
