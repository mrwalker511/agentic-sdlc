def truncate(text: str, limit: int) -> str:
    if limit < 4:
        raise ValueError("limit must be at least 4")
    if len(text) <= limit:
        return text
    cut = text[: limit - 3]
    if " " in cut:
        cut = cut[: cut.rfind(" ")]
    return cut.rstrip() + "..."
