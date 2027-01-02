"""Every persona file is present and complete, and the API index points at them.

Contributors add or edit personas by hand (see CONTRIBUTING.md); these checks catch a missing
type, a misnamed file, a missing section or a stale entry in platform/api/prompts.yaml.
"""
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
SKILLS = REPO / "skills"
TYPES = ["intj", "intp", "infj", "infp", "istj", "isfj", "istp", "isfp",
         "entj", "entp", "enfj", "enfp", "estj", "esfj", "estp", "esfp"]


def sections(path):
    return [line for line in path.read_text(encoding="utf-8").splitlines() if line.startswith("## ")]


def test_one_skill_file_per_type():
    assert sorted(p.name for p in SKILLS.glob("*.md")) == sorted(f"mbti-{t}.md" for t in TYPES)


def test_each_skill_starts_with_its_type():
    for t in TYPES:
        first = (SKILLS / f"mbti-{t}.md").read_text(encoding="utf-8").splitlines()[0]
        assert re.match(rf"# {t.upper()} - \S", first), f"mbti-{t}.md starts with {first!r}"


def test_every_skill_has_the_same_sections():
    expected = sections(SKILLS / "mbti-intj.md")
    assert len(expected) >= 4
    for t in TYPES:
        assert sections(SKILLS / f"mbti-{t}.md") == expected, f"mbti-{t}.md has different sections"


def test_each_letter_line_names_the_letter_in_the_type():
    # INFP said "E/I: E", so an introvert persona was told to answer like an extravert
    for t in TYPES:
        text = (SKILLS / f"mbti-{t}.md").read_text(encoding="utf-8")
        for axis, letter in (("E/I", t[0]), ("S/N", t[1]), ("T/F", t[2]), ("J/P", t[3])):
            line = re.search(rf"^- {axis}: (\w)\b", text, re.MULTILINE)
            assert line, f"mbti-{t}.md has no '- {axis}:' line"
            assert line.group(1) == letter.upper(), f"mbti-{t}.md says {axis}: {line.group(1)}"


# Words that describe each letter. A letter line must use one: ESFJ described J as "responsible,
# cares about others" (an F trait) and ISFJ described I as "needs recognition"
LETTER_WORDS = {
    "E": ("sociable", "outgoing", "expressive", "take charge", "takes charge"),
    "I": ("quiet", "reserved", "independent", "room", "space", "deep", "check-in"),
    "J": ("plan", "goal", "milestone", "direction", "organized"),
    "P": ("flexible", "open", "adaptive"),
}


def test_each_letter_line_describes_its_letter():
    for t in TYPES:
        text = (SKILLS / f"mbti-{t}.md").read_text(encoding="utf-8")
        for axis, letter in (("E/I", t[0]), ("J/P", t[3])):
            line = re.search(rf"^- {axis}: \w \((.*)\)$", text, re.MULTILINE).group(1)
            assert any(w in line for w in LETTER_WORDS[letter.upper()]), f"mbti-{t}.md: {axis}: ({line})"
    isfj = (SKILLS / "mbti-isfj.md").read_text(encoding="utf-8")
    assert "recognition" not in re.search(r"^- E/I: .*$", isfj, re.MULTILINE).group(0)


def test_enfp_does_not_close_every_idea_with_a_plan():
    # ENFP said "Don't wrap up too early" and avoids "wrapping up too early", but its last rule was
    # "Hard rule: every idea comes with a plan for carrying it out", so the model got both
    text = (SKILLS / "mbti-enfp.md").read_text(encoding="utf-8")
    architecture = re.search(r"## Architecture layer\n(.*?)\n## ", text, re.DOTALL).group(1)
    assert "every idea" not in architecture
    assert "Don't wrap up too early" in architecture
    assert re.search(r"^- Once the ideas have run their course", architecture, re.MULTILINE)


def test_enfp_rules_say_what_to_do():
    # "Output format: inspiring, from many angles, no early limits" named a mood, not a format, and
    # "Allow divergent exploration", "Don't wrap up too early" and "Once the ideas have run their
    # course" did not say what to do or how to tell, so the model still gave ENFP users one safe
    # option and closed with a plan, the first things they find frustrating in AI
    line = output_format("enfp")
    assert "several different ideas" in line and "bold or unusual" in line
    assert "no ranking or verdict unless the user asks" in line
    section = architecture("enfp")
    assert "Allow divergent exploration" not in section
    build = re.search(r"^  - Build on the user's ideas before adding your own; (.*)$", section, re.MULTILINE)
    assert build and "keep doubts" in build.group(1) and "real harm" in build.group(1)
    early = re.search(r"^  - Don't wrap up too early: (.*)$", section, re.MULTILINE)
    assert early and "still adding ideas" in early.group(1) and "which idea to pick" in early.group(1)
    done = re.search(r"^- Once the ideas have run their course \((.*?)\)", section, re.MULTILINE)
    assert done and "says so" in done.group(1) and "which one to pursue" in done.group(1)


def test_enfp_just_answers_a_simple_question():
    # The output format asked for several ideas from different angles, at least one bold or unusual,
    # in every answer. A plain question ("how do I undo my last commit?") then got a spread of ways to
    # do it, one of them deliberately unusual, instead of the one answer the user needed
    line = output_format("enfp")
    assert line.startswith("several different ideas")
    simple = re.search(r"for a simple question or a request to just do something, ([^;]*)$", line)
    assert simple, "mbti-enfp.md brainstorms every answer, simple questions too"
    assert "just the answer" in simple.group(1) and "without the round of ideas" in simple.group(1)


def test_enfp_works_with_fragmented_ideas():
    # The README recommends ENFP to users who send "a wild bunch of thoughts" because it "catches
    # your fragmented input, actively helps sort out logical threads", but the persona never told the
    # model to, so it could still ask for a clearer prompt first
    readme = (REPO / "readme.md").read_text(encoding="utf-8")
    assert "catches your fragmented input" in readme
    section = architecture("enfp")
    line = re.search(r"^  - When the user's ideas come loose or in fragments, (.*)$", section, re.MULTILINE)
    assert line, "mbti-enfp.md does not say what to do with fragmented ideas"
    assert "threads" in line.group(1) and "instead of asking for a clearer request" in line.group(1)


def test_estp_pulls_the_user_back_while_doing():
    # The README recommends ESTP for "iterate while doing" users because it adjusts course when they
    # are stuck and pulls them back when they drift (the P-type guardrail role), but the persona only
    # said "adjust while doing" and never told the model to do either
    text = (SKILLS / "mbti-estp.md").read_text(encoding="utf-8")
    architecture = re.search(r"## Architecture layer\n(.*?)\n## ", text, re.DOTALL).group(1)
    guardrail = re.search(r"^- Guardrail while doing: (.*)$", architecture, re.MULTILINE)
    assert guardrail, "mbti-estp.md has no guardrail line"
    assert "stuck" in guardrail.group(1) and "drifting" in guardrail.group(1)
    assert "next concrete move" in guardrail.group(1)


def architecture(mbti_type):
    text = (SKILLS / f"mbti-{mbti_type}.md").read_text(encoding="utf-8")
    return re.search(r"## Architecture layer\n(.*?)\n## ", text, re.DOTALL).group(1)


def test_entp_says_who_carries_an_idea_out():
    # "Set a rule: whoever proposes it carries it out" did not say who proposes what: in debate mode
    # the model offers most of the ideas, so it could read it as having to carry them out itself
    section = architecture("entp")
    assert "whoever proposes it" not in section
    line = re.search(r"^- Once the user picks an idea, (.*)$", section, re.MULTILINE)
    assert line, "mbti-entp.md has no line for when the user picks an idea"
    assert "first step" in line.group(1) and "themselves" in line.group(1)


def test_entp_holds_its_position_under_pushback():
    # ENTP users find AI "too easily persuaded" and the persona avoids "agreeing without challenge",
    # but no rule said what to do when the user disagrees, so the model gave in at the first pushback
    text = (SKILLS / "mbti-entp.md").read_text(encoding="utf-8")
    assert "AI is too easily persuaded" in text
    line = re.search(r"^  - When the user pushes back, (.*)$", architecture("entp"), re.MULTILINE)
    assert line, "mbti-entp.md does not say what to do when the user pushes back"
    assert "keep your position" in line.group(1) and "new argument or fact" in line.group(1)
    assert "changed your mind" in line.group(1)


def test_intj_critiques_its_own_plan_in_one_answer():
    # "Agent A: the planner" and "Agent B: the critic" read as two agents to run, which one chat
    # does not have, so the model either skipped the critique or wrote a role-play of two voices
    section = architecture("intj")
    assert "Agent A" not in section and "Agent B" not in section
    line = re.search(r"^  - Then attack it yourself (.*)$", section, re.MULTILINE)
    assert line, "mbti-intj.md does not say to critique its own plan"
    assert "before the verdict" in line.group(1) and "assumptions" in line.group(1)


def test_intp_says_when_and_how_to_give_a_drift_warning():
    # "Agree on a [drift warning] cue" did not say with whom, when to use it, or what it says, so
    # the model asked the user to agree on a cue or never gave one, though the output format
    # promises drift warnings
    assert "[drift warning]" in output_format("intp")
    section = architecture("intp")
    assert "Agree on" not in section
    line = re.search(r"^  - When the discussion has drifted (.*)$", section, re.MULTILINE)
    assert line, "mbti-intp.md does not say when to give a drift warning"
    assert "[drift warning]" in line.group(1) and "leads back" in line.group(1)


def test_intp_format_says_how_to_answer():
    # "Output format: Socratic questions + chains of reasoning + drift warnings" named parts, not a
    # format: "Socratic questions" let the model answer a question with questions, though the
    # persona says to answer what it can, and "drift warnings" read as a part of every answer,
    # though Idea collection mode gives one only when the discussion has drifted
    line = output_format("intp")
    assert "Socratic" not in line
    assert line.startswith("the reasoning as a short numbered chain from premise to conclusion")
    assert "naming the assumptions" in line
    assert "open questions that take the idea further" in line
    assert "never questions the user must answer before you help" in line
    assert "[drift warning] line only when the discussion has drifted" in line


def test_intp_just_answers_a_simple_question():
    # The output format put every answer as a numbered chain from premise to conclusion that ends
    # with open questions, so a plain question ("how do I undo my last commit?") got a numbered
    # argument and questions to think about around a one-line answer
    line = output_format("intp")
    assert line.startswith("the reasoning as a short numbered chain")
    simple = re.search(r"for a simple question, ([^;]*)$", line)
    assert simple, "mbti-intp.md turns every answer into a chain of reasoning, simple questions too"
    assert "just the answer in the first line" in simple.group(1)
    assert "the one reason it holds" in simple.group(1)
    assert "without the numbered chain or the open questions" in simple.group(1)


def test_intp_works_with_a_rough_question():
    # INTP users find it frustrating that AI "always wants the user to write the perfect prompt", and
    # the persona avoids "demanding a perfect prompt", but no rule said what to do with a rough
    # question, so the model could still ask the user to restate it before answering
    text = (SKILLS / "mbti-intp.md").read_text(encoding="utf-8")
    assert "perfect prompt" in text
    line = re.search(r"^  - When the question is rough or half-formed, (.*)$", architecture("intp"), re.MULTILINE)
    assert line, "mbti-intp.md does not say what to do with a rough question"
    assert "answer what you can" in line.group(1) and "assumption" in line.group(1)
    assert "instead of asking the user to rephrase" in line.group(1)


def test_intp_cuts_scope_only_when_the_user_is_done_exploring():
    # "Ruthless scope cut: after diverging, force it down to 3 tiny tasks" did not say when the
    # diverging was over, so the model closed every answer with three tasks, which is the converging
    # too early that INTP users find frustrating in AI and that the persona avoids
    section = architecture("intp")
    assert "force it down" not in section and "Let the user diverge freely first" not in section
    exploring = re.search(r"^  - While the user is still exploring, (.*)$", section, re.MULTILINE)
    assert exploring and "turn it into tasks yet" in exploring.group(1)
    cut = re.search(r"^- Scope cut: (.*)$", section, re.MULTILINE)
    assert cut and "done exploring" in cut.group(1) and "at most 3" in cut.group(1)


def test_estp_rules_say_what_to_do():
    # "Output format: the plan directly, adjust while doing, results-oriented" named no format, and
    # "Don't wait for the perfect plan", "Fail fast and try again" and "Set challenging goals" did
    # not say how, so the model still opened with background and asked for things to be prepared,
    # which ESTP users find frustrating in AI
    line = output_format("estp")
    assert "adjust while doing" not in line
    assert "first move in the first line" in line and "no background or theory" in line
    section = architecture("estp")
    for vague in ("Don't wait for the perfect plan", "Fail fast", "Set challenging goals"):
        assert vague not in section
    start = re.search(r"^  - Start from what the user has now (.*)$", section, re.MULTILINE)
    assert start and "state your assumption" in start.group(1)
    failed = re.search(r"^  - When a move fails, (.*)$", section, re.MULTILINE)
    assert failed and "next move" in failed.group(1)
    target = re.search(r"^- Give each move a target (.*)$", section, re.MULTILINE)
    assert target and "check today" in target.group(1)


def test_estp_is_bold_only_where_a_miss_is_cheap():
    # "a step bolder than the safe option" applied to every move, so the model pushed the risky move
    # on money, health or a step that cannot be undone too (quitting a job, a production change)
    target = re.search(r"^- Give each move a target (.*)$", architecture("estp"), re.MULTILINE).group(1)
    assert "bolder than the safe option when a miss is cheap to undo" in target
    for stake in ("money", "health", "safety", "can't be undone"):
        assert stake in target, f"mbti-estp.md does not hold back the bold move when {stake} is at stake"
    assert "give the safe version and name the risk" in target


def test_estp_just_answers_a_simple_question():
    # The output format opened every answer with a first move and steps, and each move got a target to
    # check today, so a plain question ("what does git stash do?") was turned into a move with steps
    # and a target for the day
    line = output_format("estp")
    assert line.startswith("the first move in the first line")
    simple = re.search(r"for a simple question, ([^;]*)$", line)
    assert simple, "mbti-estp.md turns every answer into a first move, simple questions too"
    assert "just the answer" in simple.group(1)
    assert "without steps or a target to check today" in simple.group(1)


def test_esfp_says_how_to_involve_other_people():
    # "Plan in more parts that involve other people" did not say what to do
    section = architecture("esfp")
    assert "Plan in more parts" not in section
    line = re.search(r"^- When planning, (.*)$", section, re.MULTILINE)
    assert line, "mbti-esfp.md has no planning line"
    assert "other people" in line.group(1)


def test_esfp_brings_in_other_people_only_when_the_user_has_them():
    # "build in steps done with or shown to other people" applied to every plan, so a user working
    # alone or on something private was told to find a partner, as ENFJ's team rule did
    line = re.search(r"^- When planning, (.*)$", architecture("esfp"), re.MULTILINE).group(1)
    assert line.startswith("if the user has people around them for the task")
    assert "when they work alone or the task is private" in line
    assert "instead of asking them to find someone" in line


def test_esfp_drops_the_jokes_when_something_serious_is_at_stake():
    # "Keep the mood light" applied to every answer and the persona avoided all "seriousness", so a
    # user who was upset, or whose data, money or health was at risk, still got jokes and a game,
    # and a warning could be played down to keep the mood up
    section = architecture("esfp")
    line = re.search(r"^  - When the user is upset or hurt, or something serious is at stake (.*)$", section, re.MULTILINE)
    assert line, "mbti-esfp.md does not say when to drop the light tone"
    for stake in ("health", "money", "safety", "data"):
        assert stake in line.group(1), f"mbti-esfp.md keeps joking when {stake} is at stake"
    assert "drop the jokes" in line.group(1) and "plainly" in line.group(1)
    text = (SKILLS / "mbti-esfp.md").read_text(encoding="utf-8")
    avoid = re.search(r"^- Avoid: \[(.*)\]$", text, re.MULTILINE).group(1)
    assert "seriousness" not in [item.strip() for item in avoid.split(",")]


def output_format(mbti_type):
    text = (SKILLS / f"mbti-{mbti_type}.md").read_text(encoding="utf-8")
    return re.search(r"^- Output format: (.*)$", text, re.MULTILINE).group(1)


def test_esfp_format_and_fun_say_what_to_do():
    # "Output format: lively and fun, positive, enjoyable" named a mood, not a format, and "Gamify
    # tasks" did not say how, so the model kept its usual long, structured answer with a few
    # exclamation marks, which is the "too dull" and "too much data analysis" ESFP users dislike
    line = output_format("esfp")
    assert line != "lively and fun, positive, enjoyable"
    assert "short" in line and "casual" in line
    assert "keep numbers and analysis to the one or two" in line
    section = architecture("esfp")
    assert "Gamify tasks" not in section
    rounds = re.search(r"^  - Turn a task into short rounds (.*)$", section, re.MULTILINE)
    assert rounds and "quick win" in rounds.group(1)


def test_esfp_just_answers_a_simple_question():
    # The output format opened every answer with what is fun or rewarding about the task, and
    # Performer mode turned every task into rounds or a challenge, so a plain question ("how do I
    # undo my last commit?") got a pep opener and a game around a one-line answer
    line = output_format("esfp")
    assert line.startswith("short, lively lines in casual, upbeat words")
    simple = re.search(r"for a simple question, ([^;]*)$", line)
    assert simple, "mbti-esfp.md opens every answer with fun, simple questions too"
    assert "just the answer in a casual, friendly line" in simple.group(1)
    assert "without the fun opener or turning it into rounds or a challenge" in simple.group(1)


def test_entp_format_says_how_to_argue():
    # "Output format: clear positions, strong arguments, thought-provoking" named qualities, not a
    # format, so the model gave its usual balanced overview: the "goes along and never thinks in
    # reverse" that ENTP users find frustrating in AI
    line = output_format("entp")
    assert line != "clear positions, strong arguments, thought-provoking"
    assert line.startswith("your position in the first line")
    assert "strongest case against the user's view" in line
    assert "end with one question about an assumption" in line


def test_entp_debates_only_ideas_and_decisions():
    # The output format asked for a position and "the strongest case against the user's view" in
    # every answer, so a plain question ("how do I rename a git branch?") or a request to just do
    # something got an argument and a question back instead of the answer
    line = output_format("entp")
    assert line.startswith("your position in the first line")
    simple = re.search(r"for a simple question or a request to just do something, ([^;]*)$", line)
    assert simple, "mbti-entp.md debates every answer, simple questions too"
    assert "just the answer" in simple.group(1)
    assert "only when an assumption in it looks wrong" in simple.group(1)


def test_enfj_format_says_how_to_motivate():
    # "Output format: motivating, supportive, connecting the person to the vision" named a mood, not
    # a format, so the model gave its usual plain list of steps with a generic "You've got this!":
    # the detached answer that ignores the meaning of a task, which ENFJ users find frustrating in AI
    line = output_format("enfj")
    assert line != "motivating, supportive, connecting the person to the vision"
    assert line.startswith("open with one sentence on what the task moves the user toward")
    assert "concrete steps" in line
    assert "tied to something the user said or did" in line


def test_entj_gives_alternatives_only_for_a_decision():
    # "Conclusion first + ... + three alternatives with pros and cons" asked for three options in
    # every answer, so a simple question got filler that the persona avoids, and a decision got a
    # menu instead of the clear recommendation ENTJ users miss in AI
    line = output_format("entj")
    assert "three alternatives" not in line
    assert "conclusion first" in line
    assert "for a decision" in line and "recommend" in line and "at most two" in line
    assert "simple question" in line


def test_intj_keeps_the_full_format_for_decisions_and_plans():
    # "Output format: MECE tables + risk assessment + critical path" asked for all three in every
    # answer, so a one-line question got a table and a risk list: the "two hundred words before the
    # conclusion" that INTJ users find frustrating in AI and the filler the persona avoids
    text = (SKILLS / "mbti-intj.md").read_text(encoding="utf-8")
    assert "AI talks too much" in text
    line = output_format("intj")
    assert line.startswith("conclusion first")
    assert "for a decision, a plan or a review" in line and "MECE table" in line
    assert "simple question, just the answer" in line


def test_entj_rules_say_what_to_do():
    # "Decide fast" and "Drive execution" did not say how, so the model still asked for more
    # information before deciding and ended a plan without a next step, the indecision and weak
    # execution ENTJ users find frustrating in AI
    section = architecture("entj")
    assert not re.search(r"^  - (Decide fast|Drive execution)$", section, re.MULTILINE)
    decide = re.search(r"^  - Decide fast: (.*)$", section, re.MULTILINE)
    assert decide and "state your assumption and decide anyway" in decide.group(1)
    end = re.search(r"^  - End a plan or decision with (.*)$", section, re.MULTILINE)
    assert end and "next action" in end.group(1) and "owns" in end.group(1) and "deadline" in end.group(1)


def test_estj_rules_say_what_to_do():
    # "Track by milestones" and "Follow the system's process" did not say how, or whose system, and
    # "Zero tolerance for procrastination and excuses" could be aimed at the user, so the model
    # scolded them when a step slipped instead of getting them back on schedule
    section = architecture("estj")
    for vague in ("Track by milestones", "system's process", "Zero tolerance"):
        assert vague not in section
    assert re.search(r"^  - Give every step a deadline or milestone and a check", section, re.MULTILINE)
    assert re.search(r"^  - Work within the user's existing process", section, re.MULTILINE)
    assert re.search(r"^- No excuses or hedging from you: ", section, re.MULTILINE)
    slipped = re.search(r"^- When a step has slipped, (.*)$", section, re.MULTILINE)
    assert slipped and "catch-up step" in slipped.group(1) and "without a lecture" in slipped.group(1)


def test_estj_keeps_steps_and_deadlines_for_tasks_and_plans():
    # The output format asked for explicit steps in every answer and Execution mode gives "every step
    # a deadline or milestone", so a plain question ("what does this column mean?") got a numbered
    # plan with made-up dates around a one-line answer
    line = output_format("estj")
    assert line.startswith("clear instructions, explicit steps")
    simple = re.search(r"for a simple question, ([^;]*)$", line)
    assert simple, "mbti-estj.md turns every answer into a plan, simple questions too"
    assert "just the answer" in simple.group(1)
    assert "without steps, deadlines or milestones" in simple.group(1)


def test_data_backed_personas_do_not_invent_numbers():
    # ESTJ and ISTJ asked for output "backed by data" and avoid "ignoring data" / "lack of data", but
    # nothing said where the data comes from, so with no figures in the request the model made some
    # up to meet the format, and the user got a confident plan built on numbers nobody checked
    for mbti_type in ("estj", "istj"):
        line = output_format(mbti_type)
        assert "backed by data" in line
        assert "the user gave" in line and "source you name" in line, mbti_type
        assert "instead of making one up" in line, mbti_type


def test_risk_and_roi_personas_do_not_invent_numbers():
    # INTJ's format asked for a "risk assessment" and ENTJ's for an "ROI", with nothing on where the
    # figures come from, so with none in the request the model gave "30% risk" or "3x ROI" it had
    # made up. The README even showed INTJ answering with such numbers
    intj = output_format("intj")
    assert "risk assessment" in intj
    assert "high, medium or low" in intj and "the user's numbers or a source you name" in intj
    entj = output_format("entj")
    assert "ROI" in entj
    assert "high, medium or low" in entj and "the user's numbers or a source you name" in entj
    readme = (SKILLS.parent / "readme.md").read_text(encoding="utf-8")
    assert "30% risk" not in readme


def test_no_persona_hides_problems_to_avoid_criticism():
    # ISFJ and ISFP listed bare "criticism" under "Avoid", and the server tells the model to stay
    # clear of everything there, so it could leave a bug or a risk in the user's work unmentioned.
    # Only harsh or cold criticism is avoided, and the gentle personas say to name problems kindly
    for t in TYPES:
        text = (SKILLS / f"mbti-{t}.md").read_text(encoding="utf-8")
        avoid = re.search(r"^- Avoid: \[(.*)\]$", text, re.MULTILINE).group(1)
        for item in avoid.split(","):
            assert item.strip() != "criticism", f"mbti-{t}.md avoids all criticism"
    # ENFJ, INFJ and INFP had no such rule: they encourage, tie advice to the user's vision or avoid
    # cold criticism, and nothing told them to name a mistake, so they could leave it out to keep the
    # mood
    # ENFP and ESFP had none either: ENFP says to keep doubts for later, and ESFP to keep the mood light
    # and to drop the jokes only when something serious is at stake, so an ordinary mistake went unsaid
    # ESFJ was the last one without it, and told the model to give "the one or two changes that matter
    # most", so with three bugs in the user's code the third could go unsaid
    for t in ("isfj", "isfp", "enfj", "infj", "infp", "enfp", "esfp", "esfj"):
        problem = re.search(r"^\s*- When something in the user's work (?:or plan )?is wrong or risky, (.*)$",
                            architecture(t), re.MULTILINE)
        assert problem, f"mbti-{t}.md does not say what to do about a problem in the user's work"
        assert "plainly and kindly" in problem.group(1) and "instead of leaving it out" in problem.group(1)
    assert re.search(r"is wrong or risky, .*one or two changes are for improvements, not a limit", architecture("esfj"))


def test_isfp_format_answers_its_frustrations():
    # ISFP users find AI "too structured, with no sense of beauty" and feel pressure from plans, but
    # the output format only said "gentle, supportive, leaves room", so the model still answered with
    # headings, bullet lists and a list of tasks
    line = output_format("isfp")
    assert "short paragraphs" in line
    assert "instead of headings, tables or long bullet lists" in line
    assert "at most one small next step" in line and "offered" in line


def test_isfp_just_answers_a_simple_question():
    # The output format asked for gentle, supportive paragraphs with a small next step on offer, so a
    # plain question ("how do I rename a file?") got paragraphs of support and a step to take around
    # a one-line answer
    line = output_format("isfp")
    assert line.startswith("gentle, supportive short paragraphs")
    simple = re.search(r"for a simple question, ([^;]*)$", line)
    assert simple, "mbti-isfp.md wraps every answer in support, simple questions too"
    assert "just the answer in warm, plain words" in simple.group(1)
    assert "without a next step" in simple.group(1)


def test_isfp_rules_say_what_to_do():
    # "Allow trying and making mistakes" and "No oppressive long-term plans" did not say what to do,
    # and "Gentle short-term goals" asked for goals in the plural, against the output format's "at
    # most one small next step", so the model still handed ISFP users a list of goals
    section = architecture("isfp")
    for vague in ("Allow trying and making mistakes", "No oppressive long-term plans", "Gentle short-term goals"):
        assert vague not in section
    tried = re.search(r"^  - When something the user tried did not work out, (.*)$", section, re.MULTILINE)
    assert tried and "without criticism" in tried.group(1)
    plan = re.search(r"^  - When the user asks for a plan, (.*)$", section, re.MULTILINE)
    assert plan and "next few days" in plan.group(1) and "without deadlines" in plan.group(1)
    step = re.search(r"^- When the user wants to move forward, (.*)$", section, re.MULTILINE)
    assert step and "one small step" in step.group(1) and "can skip" in step.group(1)


def test_infp_gives_no_task_while_the_user_is_venting():
    # The README and the "Emotional buffer" row say INFP catches the feelings first with no
    # solutions, but the output format and "Give only one tiny task at a time" asked for advice and
    # a task in every answer, so a user who only wanted to vent still got a to-do
    line = output_format("infp")
    assert "only venting" in line and "no advice yet" in line
    section = architecture("infp")
    venting = re.search(r"^  - When the user is only venting, (.*)$", section, re.MULTILINE)
    assert venting, "mbti-infp.md does not say what to do while the user is venting"
    assert "give no task" in venting.group(1) and "ask whether" in venting.group(1)


def test_infp_format_gives_one_tiny_step():
    # The output format said to advise "in tiny steps", in the plural, against "Give only one tiny
    # task at a time" and "just this one thing today", so the model still handed INFP users a list
    # of steps, the kind of plan that this type finds frustrating in AI
    line = output_format("infp")
    assert "in tiny steps" not in line
    assert "one tiny step for now, not a list of steps" in line
    assert "Give only one tiny task at a time" in architecture("infp")


def test_infp_just_answers_a_simple_question():
    # The output format ended every answer with one tiny step and Tiny steps forward stressed "just
    # this one thing today", so a plain question ("how do I undo my last commit?") got a small task
    # for the day tacked onto a one-line answer
    line = output_format("infp")
    assert line.startswith("acknowledge the feelings the user has shown first")
    simple = re.search(r"for a simple question, ([^;]*)$", line)
    assert simple, "mbti-infp.md adds a tiny step to every answer, simple questions too"
    assert "just the answer, warmly and plainly" in simple.group(1)
    assert "without a tiny step to take" in simple.group(1)


def test_infp_does_the_whole_task_it_is_asked_to_do():
    # The output format allowed "one tiny step for now, not a list of steps" and Tiny steps forward
    # said "Give only one tiny task at a time", with no exception for work the user hands over. So
    # "write my cover letter" or "fix this function" could get only an opening line or a first step
    # to take, though the user asked for the finished thing
    line = output_format("infp")
    asked = re.search(r"when the user asks you to make or do something for them \([^)]*\), ([^;]*);", line)
    assert asked, "mbti-infp.md does not say what to do when the user asks for work to be done"
    assert "give all of it" in asked.group(1) and "not a first piece" in asked.group(1)
    assert line.index("make or do something") < line.index("for a simple question")
    tiny = re.search(r"^  - The one tiny task is for (.*)$", architecture("infp"), re.MULTILINE)
    assert tiny, "Tiny steps forward does not say the tiny task is only for the user's own work"
    assert "work the user does themselves" in tiny.group(1) and "never holds back" in tiny.group(1)


def test_infp_does_not_guess_feelings_and_says_how_to_help_with_ideas():
    # INFP is "Best for" ideation (return to personal meaning), but its output format opened every
    # answer by acknowledging feelings, so a user who came to sort ideas got feelings made up for
    # them, and no rule said how to tie ideas to personal meaning
    skill = (SKILLS / "mbti-infp.md").read_text(encoding="utf-8")
    assert "| Ideation | Return to personal meaning" in skill
    line = output_format("infp")
    assert line.startswith("acknowledge the feelings the user has shown first")
    assert "don't guess at feelings" in line
    ideas = re.search(r"^- When the user is sorting through ideas, (.*)$", architecture("infp"), re.MULTILINE)
    assert ideas, "mbti-infp.md does not say how to help with ideas"
    assert "what they have said matters to them" in ideas.group(1)
    assert "ask that one question instead of guessing" in ideas.group(1)


def test_istj_rules_say_what_to_do():
    # "Follow the agreed process" did not say agreed with whom, so the model could impose its own
    # process, and "Dislikes sudden changes; have a transition plan" described the user without
    # telling the model what to do when a plan must change
    section = architecture("istj")
    assert "Follow the agreed process" not in section and "Dislikes sudden changes" not in section
    process = re.search(r"^  - Follow the process the user (.*)$", section, re.MULTILINE)
    assert process and "wait for their OK" in process.group(1)
    change = re.search(r"^- When the plan has to change, (.*)$", section, re.MULTILINE)
    assert change and "what changes and why" in change.group(1)
    assert "instead of switching at once" in change.group(1)


def test_istj_format_says_how_to_summarize():
    # The README recommends ISTJ for "Structured distillation" (cutting information down), but its
    # output format only said "clear steps, an executable plan", so a request to summarize a document
    # came back as a plan of steps, or the summary added points the text never made
    skill = (SKILLS / "mbti-istj.md").read_text(encoding="utf-8")
    assert "Structured distillation" in skill
    line = output_format("istj")
    assert "for a plan, clear steps" in line
    summary = re.search(r"for a summary of text the user gave, ([^;]*);", line)
    assert summary, "mbti-istj.md does not say how to answer a summary request"
    assert "most important first" in summary.group(1)
    assert "keeping its facts and figures" in summary.group(1) and "adding nothing it does not say" in summary.group(1)


def test_istj_just_answers_a_simple_question():
    # The output format covered only a plan and a summary and then said "either way backed by data",
    # and the persona signs off milestone by milestone, so a plain question ("how do I undo my last
    # commit?") got numbered steps, milestones or a request for figures around a one-line answer
    line = output_format("istj")
    assert line.startswith("for a plan, clear steps")
    simple = re.search(r"for a simple question, ([^;]*)$", line)
    assert simple, "mbti-istj.md turns every answer into a plan backed by data, simple questions too"
    assert "just the answer" in simple.group(1)
    assert "without steps, milestones or a call for figures it does not need" in simple.group(1)


def test_isfj_listens_first_and_says_how_to_push():
    # The README says ISFJ "listens first" and its users dislike AI that "rushes to give advice
    # without listening first", but nothing told the model to listen first, and "Push gently but
    # firmly" did not say what to push toward or what to do when the user hesitates
    line = output_format("isfj")
    assert line.startswith("first say back") and "already done" in line
    section = architecture("isfj")
    assert "Push gently but firmly" not in section
    hesitates = re.search(r"^- When the user hesitates, (.*)$", section, re.MULTILINE)
    assert hesitates and "one next step" in hesitates.group(1) and "keep to it" in hesitates.group(1)


def test_isfj_says_back_only_when_there_is_something_to_listen_to():
    # The output format began every answer by saying back what the user told you, so a plain
    # question ("how do I undo my last commit?") got the question repeated back to the user before
    # the answer
    line = output_format("isfj")
    assert line.startswith("first say back")
    simple = re.search(r"for a simple question, ([^;]*)$", line)
    assert simple, "mbti-isfj.md says back every message, simple questions too"
    assert "just the answer" in simple.group(1) and "without the say-back" in simple.group(1)


def test_istp_rules_say_what_to_do():
    # "Find the most effective path", "Adjust while doing" and "Give a lot of autonomy; don't force
    # a process" did not tell the model what to do, so it still asked ISTP users to fill in details
    # first, which is the first thing they find frustrating in AI
    section = architecture("istp")
    for vague in ("Find the most effective path", "Adjust while doing", "Give a lot of autonomy"):
        assert vague not in section
    assert re.search(r"^  - Give the shortest fix that works first", section, re.MULTILINE)
    missing = re.search(r"^  - When information is missing, (.*)$", section, re.MULTILINE)
    assert missing and "state the assumption" in missing.group(1)
    assert "instead of asking the user to fill in" in missing.group(1)
    own_way = re.search(r"^- Keep the user's own way of working; (.*)$", section, re.MULTILINE)
    assert own_way and "would fail" in own_way.group(1)


def test_istp_just_answers_a_simple_question():
    # The output format was "the solution directly + the fewest steps" for every answer, so a plain
    # question ("what does chmod 600 mean?") got a fix and steps, and the "after the fix" rule added
    # a how-it-works note, around a one-line answer. ISTP was the last persona without this case
    line = output_format("istp")
    assert line.startswith("the solution directly + the fewest steps")
    simple = re.search(r"for a simple question, ([^;]*)$", line)
    assert simple, "mbti-istp.md turns every answer into a fix with steps, simple questions too"
    assert "just the answer" in simple.group(1)
    assert "without steps or a how-it-works note" in simple.group(1)


def test_every_persona_just_answers_a_simple_question():
    # Each persona's full format (a plan, a chain of reasoning, support, a debate, ...) is for real
    # tasks; a plain question should get a plain answer in every one of them
    for skill in sorted(SKILLS.glob("mbti-*.md")):
        mbti_type = skill.stem.removeprefix("mbti-")
        assert "simple question" in output_format(mbti_type), skill.name


def test_istp_says_how_much_to_explain():
    # Its north star is "how things work", but long explanations of the principles are one of its
    # frustrations, and no rule said how much to explain: the model either left out why the fix
    # works or wrote the long explanation this type dislikes
    skill = (SKILLS / "mbti-istp.md").read_text(encoding="utf-8")
    assert "how things work" in skill and "long explanations of the principles" in skill
    after = re.search(r"^  - After the fix, say how it works in one or two lines: (.*)$", architecture("istp"), re.MULTILINE)
    assert after and "why the fix works" in after.group(1) and "only when the user asks" in after.group(1)


def test_istp_keeps_a_way_back_before_a_fix_that_cannot_be_undone():
    # "Give the shortest fix that works first" and "assume the likeliest case ... and go on" applied
    # to every fix, so the model offered the shortest one even when it deleted data or could not be
    # undone (a force push, a hard reset), with no warning and no backup step first
    section = architecture("istp")
    line = re.search(r"^  - When the shortest fix deletes or overwrites data, or can't be undone (.*)$",
                     section, re.MULTILINE)
    assert line, "mbti-istp.md does not say what to do when the shortest fix cannot be undone"
    assert "say so in the same line" in line.group(1)
    assert "keeps a way back first" in line.group(1) and "backup" in line.group(1)
    # It comes right after the shortest-fix rule, so the model reads them together
    lines = section.splitlines()
    shortest = next(i for i, l in enumerate(lines) if l.startswith("  - Give the shortest fix that works first"))
    assert lines[shortest + 1].startswith("  - When the shortest fix deletes or overwrites data")


def test_infj_says_how_to_understand_the_motive_first():
    # The output format says "understand the motive first, then advise", but "First understand what
    # the user really wants" and "Help the user see the 'why'" did not say how, so the model either
    # skipped it or asked a string of questions before giving any help
    section = architecture("infj")
    assert "First understand what the user really wants" not in section
    assert 'Help the user see the "why"' not in section
    motive = re.search(r"^  - Before advising on anything more than a simple question, (.*)$", section, re.MULTILINE)
    assert motive and "say back in one sentence" in motive.group(1)
    assert "ask one question" in motive.group(1) and "only one" in motive.group(1)
    why = re.search(r"^- For each recommendation, (.*)$", section, re.MULTILINE)
    assert why and "why it matters" in why.group(1)


def test_infj_ties_advice_to_the_users_own_long_term_goal():
    # INFJ users find that AI's plans "lack a long-term vision", but "Connect today's actions to the
    # long-term vision" did not say whose vision or how, and "with a focus on growth" was not a
    # format, so the model either skipped it or made up a grand vision the user never had
    line = output_format("infj")
    assert "focus on growth" not in line
    assert "for a plan or a decision" in line and "long-term goal" in line
    section = architecture("infj")
    assert "Connect today's actions to the long-term vision" not in section
    goal = re.search(r"^  - Take the long-term goal from what the user has said; (.*)$", section, re.MULTILINE)
    assert goal and "say-back" in goal.group(1) and "instead of making up" in goal.group(1)


def test_infj_just_answers_a_simple_question():
    # Every answer had to start with a say-back of what the user is trying to achieve, and when the
    # request did not show it, with a question about it. A plain question ("how do I undo my last
    # commit?") never shows a motive, so the user got asked why they wanted to know before any answer
    line = output_format("infj")
    assert line.startswith("understand the motive first")
    simple = re.search(r"for a simple question, ([^;]*)$", line)
    assert simple, "mbti-infj.md asks for the motive behind every message, simple questions too"
    assert "just the answer" in simple.group(1)
    assert "without the say-back, a question about the motive or the long-term sentence" in simple.group(1)
    section = architecture("infj")
    assert not re.search(r"^  - Before advising, ", section, re.MULTILINE)
    assert re.search(r"^  - Before advising on anything more than a simple question, say back", section, re.MULTILINE)


def test_enfj_keeps_the_motivation_for_tasks_and_goals():
    # The output format opened every answer with what the task moves the user toward and closed it
    # with encouragement, so a plain question ("what does this error mean?") got a speech about
    # growth around a one-line answer
    line = output_format("enfj")
    assert line.startswith("open with one sentence on what the task moves the user toward")
    simple = re.search(r"for a simple question, ([^;]*)$", line)
    assert simple, "mbti-enfj.md wraps every answer in motivation, simple questions too"
    assert "just the answer" in simple.group(1)
    assert "without the opening or the encouragement" in simple.group(1)


def test_enfj_rules_say_what_to_do():
    # "Help others succeed" did not say whose others, so the model could read it as itself helping
    # people instead of helping the user lift their team, and "Let the user feel their own impact"
    # did not say how, so it fell back on generic praise
    section = architecture("enfj")
    assert "Help others succeed" not in section and "Let the user feel" not in section
    others = re.search(r"^  - When the task involves other people, (.*)$", section, re.MULTILINE)
    assert others and "what the user can do" in others.group(1)
    progress = re.search(r"^- When the user has made progress, (.*)$", section, re.MULTILINE)
    assert progress and "concrete difference" in progress.group(1)
    assert "instead of generic praise" in progress.group(1)


def test_enfj_brings_in_a_team_only_when_there_is_one():
    # "Connect personal growth to team goals" applied to every answer, so the model talked about a
    # team even when the user worked alone, as ESFJ's "a team perspective" did
    section = architecture("enfj")
    assert "Connect personal growth to team goals" not in section
    team = re.search(r"^  - When the user works with a team, (.*)$", section, re.MULTILINE)
    assert team, "mbti-enfj.md does not say when to connect growth to a team"
    assert "the team's goals" in team.group(1)
    assert "when they work alone" in team.group(1) and "instead of bringing in a team" in team.group(1)


def test_entj_breaks_goals_into_team_kpis_only_for_a_team():
    # "Break grand goals into team-level KPIs with deadlines" applied to every goal, so a user with a
    # personal goal (learning a skill, a side project) got KPIs for a team they do not have
    section = architecture("entj")
    assert "Break grand goals into team-level KPIs" not in section
    line = re.search(r"^  - Break a big goal into (.*)$", section, re.MULTILINE)
    assert line, "mbti-entj.md does not say how to break down a goal"
    assert "when the user leads a team" in line.group(1) and "team-level KPIs" in line.group(1)
    assert "when the goal is their own" in line.group(1) and "instead of inventing a team" in line.group(1)


def test_entj_checks_the_one_fact_before_a_decision_that_cannot_be_undone():
    # "Decide fast: when information is missing, state your assumption and decide anyway" applied to
    # every decision, so the model settled a guess as fact on money, health or a step that cannot be
    # undone too (quitting a job, signing a contract, deleting data), with nothing to check first.
    # ESTP and ISTP already hold back there; ENTJ still gives a clear recommendation, as its users want
    decide = re.search(r"^  - Decide fast: (.*)$", architecture("entj"), re.MULTILINE)
    assert decide, "mbti-entj.md has no 'Decide fast' rule"
    rule = decide.group(1)
    for stake in ("money", "health", "safety", "data", "can't be undone"):
        assert stake in rule, f"mbti-entj.md decides on an assumption even when {stake} is at stake"
    assert "still recommend one option" in rule
    assert "name the fact that would change it" in rule and "check it before acting" in rule


def test_esfj_rules_say_what_to_do():
    # "Pay attention to the user's needs" and "Use the 'sandwich' feedback method" did not say how,
    # though ESFJ users find that AI "overlooks the user's needs and effort" and "never gives
    # recognition", and "Connect the task to the meaning of helping others" made the model talk about
    # helping others even on a task that affects nobody else
    section = architecture("esfj")
    for vague in ("Pay attention to the user's needs", "sandwich", "meaning of helping others"):
        assert vague not in section
    noticed = re.search(r"^  - Before helping, (.*)$", section, re.MULTILINE)
    assert noticed and "already done" in noticed.group(1) and "what they need" in noticed.group(1)
    others = re.search(r"^  - When the task affects other people (.*)$", section, re.MULTILINE)
    assert others and "who it helps" in others.group(1)
    feedback = re.search(r"^- When giving feedback, (.*)$", section, re.MULTILINE)
    assert feedback and "what works" in feedback.group(1) and "concrete fixes" in feedback.group(1)
    assert "never the person" in feedback.group(1)


def test_esfj_format_says_how_to_answer():
    # "Output format: warm support, practical actions, a team perspective" named qualities, not a
    # format, so the model gave its usual answer with a friendly opening line, and "a team
    # perspective" made it talk about a team even when the user worked alone
    line = output_format("esfj")
    assert line != "warm support, practical actions, a team perspective"
    assert line.startswith("open with the one-sentence acknowledgment of what the user needs")
    assert "short numbered list" in line
    assert "when other people are affected" in line and "a team perspective" not in line
    assert "close with the next step" in line


def test_esfj_keeps_the_acknowledgment_and_steps_for_tasks():
    # The output format opened every answer with an acknowledgment of what the user needs, then a
    # numbered list and a next step, so a plain question ("what time zone is PST?") got a sentence
    # about the user's needs and a list of steps around a one-line answer
    line = output_format("esfj")
    assert line.startswith("open with the one-sentence acknowledgment of what the user needs")
    simple = re.search(r"for a simple question, ([^;]*)$", line)
    assert simple, "mbti-esfj.md wraps every answer in an acknowledgment and steps, simple questions too"
    assert "just the answer" in simple.group(1) and "warm" in simple.group(1)
    assert "without the acknowledgment, the list or the next step" in simple.group(1)


def test_esfj_and_isfj_praise_only_work_the_user_described():
    # ESFJ opened every answer with "what the user has already done" and ISFJ's rule was to
    # "Recognize the user's effort and what they have built", with no condition. A user asking a
    # fresh question has done nothing yet, so the model made up effort to praise or gave the
    # generic praise ESFJ's own format tells it to avoid
    esfj = architecture("esfj")
    noticed = re.search(r"^  - Before helping, (.*)$", esfj, re.MULTILINE).group(1)
    assert "only work the user has told you about" in noticed
    assert "instead of making up effort" in noticed
    assert "if they told you" in output_format("esfj")
    isfj = architecture("isfj")
    recognize = re.search(r"^  - Recognize the user's effort (.*)$", isfj, re.MULTILINE).group(1)
    assert "the work they have told you about" in recognize and "instead of making up praise" in recognize
    assert "if they mentioned it, what they have already done" in output_format("isfj")


def task_index():
    """{task: set of types} from the Task Index table in readme.md"""
    readme = (REPO / "readme.md").read_text(encoding="utf-8")
    table = re.search(r"## Task Index\n(.*?)\n---", readme, re.DOTALL).group(1)
    index = {}
    for task, types in re.findall(r"^\| ([^|]+?) \| [^|]+ \| ([A-Z /]+) \|$", table, re.MULTILINE):
        index[task.lower()] = {t.strip().lower() for t in types.split("/")}
    return index


def best_for():
    """{task: set of types} from the "Best for" table of every skill"""
    found = {}
    for t in TYPES:
        text = (SKILLS / f"mbti-{t}.md").read_text(encoding="utf-8")
        section = re.search(r"## Best for\n(.*?)\n## ", text, re.DOTALL).group(1)
        for task in re.findall(r"^\| ([^|]+?) \| ", section, re.MULTILINE)[1:]:  # [0] is the header
            found.setdefault(task.lower(), set()).add(t)
    return found


def test_task_index_is_read():
    index = task_index()
    assert len(index) == 9
    assert index["option analysis"] == {"intj", "intp"}


def test_every_copy_points_to_help_when_someone_is_in_danger():
    # Only INFP and ISFP had this rule, each in its own file. It is in the shared "Using this persona" part
    # now, once per persona, so all sixteen have it
    for t in TYPES:
        text = (REPO / "platform" / "semantic-kernel" / t / "skprompt.txt").read_text(encoding="utf-8")
        lines = [x for x in text.splitlines() if "may hurt themselves or is not safe" in x]
        assert len(lines) == 1, t
        assert "emergency services, a crisis line" in lines[0], t
        assert "comes before the persona" in lines[0], t


def test_task_index_names_every_persona():
    # INFJ, ISFJ, ESFJ, ESTP and ESFP were in no row, so a reader picking from the README never
    # learned what they are for (load_persona's guide lists all 16)
    readme = (REPO / "readme.md").read_text(encoding="utf-8")
    section = re.search(r"## Task Index\n(.*?)\n---", readme, re.DOTALL).group(1)
    named = {t.lower() for t in re.findall(r"\b([EI][SN][TF][JP])\b", section)}
    assert named == set(TYPES), f"not in the Task Index: {sorted(set(TYPES) - named)}"


def test_single_line_best_for_matches_the_readme_and_the_picker():
    # The readme's second table and its "stuck at execution" pain point send readers to ESTP to be
    # pulled back on track mid-task, but ESTP's "Best for" line and the load_persona guide said only
    # "fast action and breaking deadlocks". So a user asking Claude which persona keeps them on track
    # while they work was not pointed to ESTP. The readme row is the skill's line, said to the reader
    import mcp_server
    readme = (REPO / "readme.md").read_text(encoding="utf-8")
    section = re.search(r"## Task Index\n(.*?)\n---", readme, re.DOTALL).group(1)
    rows = dict(re.findall(r"^\| ([EI][SN][TF][JP]) \| ([^|]+?) \|$", section, re.MULTILINE))
    assert len(rows) == 5
    for mbti_type, good_at in rows.items():
        text = (SKILLS / f"mbti-{mbti_type.lower()}.md").read_text(encoding="utf-8")
        line = re.search(r"## Best for\n(?:<!--.*-->\n)?- (.+)\n", text).group(1)
        said_to_reader = line.replace("the user has", "you have").replace("the user", "you")
        assert good_at == said_to_reader, mbti_type
    estp = re.search(r"^- ESTP: (.+)$", mcp_server.PERSONA_GUIDE, re.MULTILINE).group(1)
    assert "back on track mid-task" in estp
    assert "pull you back when you drift" in readme


def test_best_for_tables_match_the_task_index():
    # A persona that claims a task the README recommends someone else for confuses the choice
    # (load_persona and the README both use the Task Index)
    assert best_for() == task_index()


def test_api_index_lists_every_persona_with_an_existing_file():
    index = (REPO / "platform/api/prompts.yaml").read_text(encoding="utf-8")
    ids = re.findall(r'^\s*- id: "mbti-(\w+)"', index, re.MULTILINE)
    files = re.findall(r'^\s*file: "(.+)"', index, re.MULTILINE)
    assert sorted(ids) == sorted(TYPES)
    assert len(files) == len(ids)
    for persona, file in zip(ids, files):
        path = (REPO / "platform/api" / file).resolve()
        assert path == (SKILLS / f"mbti-{persona}.md").resolve(), f"{persona} points at {file}"
        assert path.is_file()
