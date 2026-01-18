def _compress_context(text: str, max_chars: int) -> str:
    if len(text) <= max_chars:
        return text
    return text[:max_chars].rstrip() + "\n\n[Contexto truncado]"


def _sanitize_text(text: str) -> str:
    return text.replace("\x00", "").strip()


def build_prompt(
    context_chunks: list[str],
    question: str,
    max_context_chars: int | None = None,
    compress: bool = True,
    sanitize: bool = False,
) -> str:
    context_text = "\n\n".join(context_chunks)
    if sanitize:
        context_text = _sanitize_text(context_text)
        question = _sanitize_text(question)
    if compress and max_context_chars:
        context_text = _compress_context(context_text, max_context_chars)
    return (
        "Eres un asistente de programacion.\n"
        "Usa SOLO el contexto proporcionado.\n"
        "Si no hay informacion suficiente, dilo claramente y no inventes.\n"
        "Incluye referencias al contexto cuando sea posible.\n\n"
        f"Contexto:\n{context_text}\n\n"
        f"Pregunta:\n{question}\n"
    )

