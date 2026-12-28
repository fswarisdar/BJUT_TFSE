from .errors import ValidationError


def clean_text(value: str, label: str, limit: int, *, allow_empty: bool = False) -> str:
    if not isinstance(value, str):
        raise ValidationError(f"{label}必须是文本。")
    value = value.strip()
    if not value and not allow_empty:
        raise ValidationError(f"{label}不能为空。")
    if len(value) > limit or "\x00" in value:
        raise ValidationError(f"{label}最多 {limit} 个字符，且不能含空字符。")
    return value


def check_id(value: int, label: str) -> None:
    if type(value) is not int or not 1 <= value <= 2**63 - 1:
        raise ValidationError(f"{label}必须是有效的正整数编号。")
