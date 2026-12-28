"""Validate questions and route them to the configured local assistant provider."""

from services.ai_provider import LocalRuleBasedProvider


_provider = LocalRuleBasedProvider()


def assistant_status():
    from services.bijli_llm import available
    status = _provider.availability()
    if available():
        status["label"] = "Qwen 2.5 / Ready locally"
    return status


def answer_question(question, context):
    if not isinstance(question, str):
        raise ValueError("Question must be text.")
    question = question.strip()
    if not question or len(question) > 1000:
        raise ValueError("Enter a question between 1 and 1000 characters.")
    return _provider.answer(question, context)
