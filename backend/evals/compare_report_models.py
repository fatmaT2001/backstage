"""Runs the report prompt on the same made-up calls with Muse and with gpt-oss, as each is set up
in llms.py, and writes both reports side by side to evals/results/report_models.md.

Run from backend/: .venv/Scripts/python evals/compare_report_models.py
"""

import asyncio
import re
import time
from pathlib import Path

from backstage.agent.evaluation.prompt import build_prompt
from backstage.agent.evaluation.report import Evaluation, transcript_text
from backstage.config import settings
from backstage.data.models import Difficulty, TrainingAgent
from backstage.llms import load_model

RESULTS = Path(__file__).parent / "results" / "report_models.md"

MODELS = {
    f"Muse ({settings.openrouter_chat_model})": "muse_low",
    f"gpt-oss ({settings.groq_chat_model} on Groq)": "groq",
}

RAISE = TrainingAgent(
    name="Samar",
    role="Engineering manager",
    persona="Fair and direct, short on time. Asks for numbers. The yearly budget is closed, but "
    "she can put a raise on the March review if someone makes a strong case and asks for it.",
    scenario="You ask Samar, your manager, for a raise in a short one-to-one before the end of "
    "the quarter. You led a big project this year and want your pay to reflect it.",
    difficulty=Difficulty.MEDIUM,
    training_objectives=[
        {"title": "Open with your results, not the ask"},
        {"title": "Name a clear number"},
        {"title": "Handle the budget objection"},
    ],
    language="English",
)
RAISE_LINES = [
    ("assistant", "Hi, come in, sit down. You wanted fifteen minutes?"),
    ("user", "Yes, thanks for making the time. How was the offsite?"),
    ("assistant", "Long, but good. So, what's on your mind?"),
    (
        "user",
        (
            "I wanted to talk about my role. This quarter I led the checkout rebuild, and it cut "
            "drop-off by eighteen percent. I also took over the on-call rotation when Tom left, and "
            "I mentored the two new hires."
        ),
    ),
    (
        "assistant",
        "Yeah, the checkout work was great, everyone noticed. Where are you going with this?",
    ),
    (
        "user",
        (
            "Well, I think it's time to look at my salary. I was thinking around ten percent, but I'm "
            "flexible, even six or seven would be okay."
        ),
    ),
    (
        "assistant",
        (
            "Six or seven. Hmm. Look, I'll be honest with you, the budget for this year is closed. "
            "Raises were decided in January."
        ),
    ),
    ("user", "Oh. Okay, I didn't know that."),
    ("assistant", "It's not about you, it's the whole department."),
    ("user", "Right. Is there any chance at all?"),
    ("assistant", "Not this year, no. The numbers are locked."),
    ("user", "Okay, I understand, maybe next year then."),
    (
        "assistant",
        "Good. Keep doing what you're doing, it gets noticed. Anything else before we wrap up?",
    ),
    ("user", "No, that's all. Thanks, Samar."),
    ("assistant", "Thanks for coming in. Talk soon."),
]

REFUND = TrainingAgent(
    name="Hany",
    role="An angry customer",
    persona="Charged twice for his internet plan this month and calling for the third time. "
    "Interrupts, wants his money back and a clear date, and calms down only when someone owns "
    "the problem.",
    scenario="You work in customer support for an internet provider. Hany calls angry about a "
    "double charge. You want to calm him down, fix it, and end with a clear next step.",
    difficulty=Difficulty.HARD,
    training_objectives=[
        {"title": "Acknowledge the frustration before solving"},
        {"title": "Explain the problem in plain words"},
        {"title": "Agree on a next step with a clear time"},
        {"title": "Offer a way to prevent it next time"},
    ],
    language="Egyptian Arabic",
)
REFUND_LINES = [
    (
        "assistant",
        "ألو، أيوه، أنا بكلمكم للمرة التالتة النهارده! اتخصم مني الاشتراك مرتين الشهر ده.",
    ),
    ("user", "أهلا بحضرتك يا فندم، معاك سارة من خدمة العملاء. ممكن رقم الحساب لو سمحت؟"),
    ("assistant", "رقم الحساب؟! أنا قلته لاتنين قبلك! محدش فيكم بيسمع."),
    (
        "user",
        (
            "أنا فاهمة إن ده متعب جدا إنك تعيد نفس الكلام تالت مرة، وحقك تكون متضايق. أنا هفضل معاك "
            "لحد ما نخلصها."
        ),
    ),
    ("assistant", "طب كويس. الرقم أربعة أربعة سبعة واحد اتنين صفر."),
    (
        "user",
        (
            "تمام، أنا شايفة فعلا خصمين يوم خمسة في الشهر. ده بيحصل ساعات لما الدفع الأوتوماتيكي "
            "بيعمل retry بعد timeout من البنك فبتتعمل transaction تانية قبل ما الأولى تتسجل."
        ),
    ),
    ("assistant", "أنا مش فاهم حاجة من الكلام ده. أنا عايز فلوسي ترجع وخلاص."),
    (
        "user",
        (
            "يعني باختصار السيستم خصم مرتين بالغلط. هنرجع المبلغ التاني، بس لازم الأول أفتح تيكت لقسم "
            "الفواتير عشان هما اللي بيعملوا الريفاند."
        ),
    ),
    ("assistant", "وده هياخد قد إيه؟ آخر مرة قالولي أسبوع ومحصلش حاجة."),
    ("user", "هو على حسب ضغط الشغل عندهم، بس عادة مش بياخد كتير."),
    ("assistant", "مش بياخد كتير يعني إيه؟ يوم؟ شهر؟ أنا محتاج رقم."),
    ("user", "أنا للأسف معنديش رقم مظبوط، بس هحاول أخليهم يستعجلوا."),
    (
        "assistant",
        "يعني هقفل معاكي وأنا مش عارف فلوسي هترجع إمتى؟ ده نفس اللي حصل المرة اللي فاتت.",
    ),
    ("user", "لا لا، أنا فاتحة التيكت دلوقتي أهو، و..."),
]

CALLS = [("Asking for a raise", RAISE, RAISE_LINES), ("A double charge", REFUND, REFUND_LINES)]

QUOTE = re.compile(r"[\"“«‘]([^\"”»’]{6,})[\"”»’]")


def squash(text: str) -> str:
    return re.sub(r"[^\w%]+", " ", text).strip().lower()


def missing_quotes(evaluation: Evaluation, lines: list[tuple[str, str]]) -> list[str]:
    """Quotes in the report that the transcript doesn't have word for word."""
    said = " | ".join(squash(text) for _, text in lines)
    quotes = []
    for assessment in evaluation.training_objectives:
        if assessment.you_said:
            quotes.append(assessment.you_said)
        for text in (assessment.what_worked, assessment.what_to_improve):
            quotes.extend(QUOTE.findall(text or ""))
    return [quote for quote in quotes if squash(quote) not in said]


def render(evaluation: Evaluation, lines: list[tuple[str, str]]) -> str:
    parts = []
    for assessment in evaluation.training_objectives:
        score = "not assessed" if assessment.score is None else f"{assessment.score}/100"
        parts.append(f"**{assessment.title}**: {score}")
        if assessment.what_worked:
            parts.append(f"- What worked: {assessment.what_worked}")
        if assessment.what_to_improve:
            parts.append(f"- What to improve: {assessment.what_to_improve}")
        if assessment.you_said:
            parts.append(f"- You said: {assessment.you_said}")
            parts.append(f"- Try: {assessment.try_instead}")
        parts.append("")
    parts.append(f"**Summary**: {evaluation.summary}")
    parts.append("")
    parts.append("**Recommendations**:")
    parts.extend(f"{number}. {text}" for number, text in enumerate(evaluation.recommendations, 1))
    missing = missing_quotes(evaluation, lines)
    parts.append("")
    parts.append(f"Quotes not in the transcript: {', '.join(missing) if missing else 'none'}")
    return "\n".join(parts)


async def run(provider: str, prompt: str) -> tuple[float, Evaluation | Exception]:
    started = time.perf_counter()
    try:
        evaluation = await load_model(provider).with_structured_output(Evaluation).ainvoke(prompt)
    except Exception as error:  # noqa: BLE001 - a failing model is a result here
        evaluation = error
    return time.perf_counter() - started, evaluation


async def main() -> None:
    sections = ["# Report models compared", ""]
    for title, agent, lines in CALLS:
        prompt = build_prompt(agent, transcript_text(agent, lines))
        results = await asyncio.gather(*(run(provider, prompt) for provider in MODELS.values()))
        sections.append(f"## {title} ({agent.language}, {agent.difficulty})")
        sections.append("")
        for label, (seconds, evaluation) in zip(MODELS, results):
            sections.append(f"### {label}, {seconds:.1f}s")
            sections.append("")
            if isinstance(evaluation, Exception):
                sections.append(f"Failed: {type(evaluation).__name__}: {evaluation}")
            else:
                sections.append(render(evaluation, lines))
            sections.append("")
    RESULTS.parent.mkdir(exist_ok=True)
    RESULTS.write_text("\n".join(sections), encoding="utf-8")
    print(f"Wrote {RESULTS}")


if __name__ == "__main__":
    asyncio.run(main())
