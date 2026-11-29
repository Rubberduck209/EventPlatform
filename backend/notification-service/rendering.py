from jinja2 import StrictUndefined
from jinja2.sandbox import SandboxedEnvironment


class RenderError(Exception):
    pass


def vnd(value) -> str:
    return f"{int(float(value)):,}".replace(",", ".") + " đ"


html_env = SandboxedEnvironment(autoescape=True, undefined=StrictUndefined)
text_env = SandboxedEnvironment(autoescape=False, undefined=StrictUndefined)
html_env.filters["vnd"] = vnd
text_env.filters["vnd"] = vnd


def render_email(subject_template: str, body_template: str, variables: dict) -> tuple[str, str]:
    """Trả về (tiêu đề, nội dung HTML). Giá trị trong variables được tự thoát ký tự HTML."""
    try:
        subject = text_env.from_string(subject_template).render(**variables)
        body = html_env.from_string(body_template).render(**variables)
    except Exception as exc:
        raise RenderError(str(exc)) from exc
    return " ".join(subject.split()), body