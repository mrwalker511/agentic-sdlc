SMALL = {"a", "an", "and", "of", "the", "to", "by", "in", "on", "or", "for"}


def title_case(text: str) -> str:
    words = text.split()
    out = []
    for i, word in enumerate(words):
        if word.isupper() and len(word) > 1:
            out.append(word)
        elif 0 < i < len(words) - 1 and word.lower() in SMALL:
            out.append(word.lower())
        else:
            out.append(word[:1].upper() + word[1:].lower())
    return " ".join(out)
