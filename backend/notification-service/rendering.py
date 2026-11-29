import html
import re

try:
    from jinja2 import StrictUndefined
    from jinja2.sandbox import SandboxedEnvironment
    _HAS_JINJA2 = True
except ImportError:
    _HAS_JINJA2 = False


class RenderError(Exception):
    pass


def vnd(value) -> str:
    return f"{int(float(value)):,}".replace(",", ".") + " đ"


if _HAS_JINJA2:
    html_env = SandboxedEnvironment(autoescape=True, undefined=StrictUndefined)
    text_env = SandboxedEnvironment(autoescape=False, undefined=StrictUndefined)
    html_env.filters["vnd"] = vnd
    text_env.filters["vnd"] = vnd


def _fallback_render(template_str: str, variables: dict, escape_html: bool) -> str:
    """Bộ render template dự phòng thuần Python khi môi trường chưa cài đặt jinja2."""
    def _eval_expr(expr: str, ctx: dict) -> str:
        parts = [p.strip() for p in expr.split("|")]
        var_path = parts[0]
        obj = ctx
        for seg in var_path.split("."):
            if isinstance(obj, dict) and seg in obj:
                obj = obj[seg]
            elif hasattr(obj, seg):
                obj = getattr(obj, seg)
            else:
                raise RenderError(f"Thiếu biến '{var_path}'")
        if obj is None:
            val_str = ""
        elif len(parts) > 1 and parts[1] == "vnd":
            try:
                val_str = vnd(obj)
            except Exception as e:
                raise RenderError(f"Lỗi định dạng tiền tệ cho '{var_path}': {e}") from e
        else:
            val_str = str(obj)
        return html.escape(val_str) if escape_html else val_str

    def _render_block(text: str, ctx: dict) -> str:
        # 1. Xử lý vòng lặp {% for item in list %}...{% endfor %}
        for_pattern = re.compile(r"\{%\s*for\s+(\w+)\s+in\s+(\w+)\s*%\}(.*?)\{%\s*endfor\s*%\}", re.DOTALL)
        while True:
            m = for_pattern.search(text)
            if not m:
                break
            loop_var, list_var, inner = m.group(1), m.group(2), m.group(3)
            if list_var not in ctx or not isinstance(ctx[list_var], list):
                raise RenderError(f"Thiếu danh sách '{list_var}'")
            rendered_items = []
            for item in ctx[list_var]:
                sub_ctx = {**ctx, loop_var: item}
                rendered_items.append(_render_block(inner, sub_ctx))
            text = text[:m.start()] + "".join(rendered_items) + text[m.end():]

        # 2. Xử lý điều kiện {% if expr %}...{% endif %}
        if_pattern = re.compile(r"\{%\s*if\s+([\w\.]+)\s*%\}(.*?)\{%\s*endif\s*%\}", re.DOTALL)
        while True:
            m = if_pattern.search(text)
            if not m:
                break
            cond_path, inner = m.group(1), m.group(2)
            obj = ctx
            for seg in cond_path.split("."):
                obj = obj.get(seg) if isinstance(obj, dict) else getattr(obj, seg, None)
            replacement = _render_block(inner, ctx) if obj else ""
            text = text[:m.start()] + replacement + text[m.end():]

        # 3. Xử lý biến {{ expr }}
        var_pattern = re.compile(r"\{\{\s*(.*?)\s*\}\}")
        return var_pattern.sub(lambda m: _eval_expr(m.group(1), ctx), text)

    return _render_block(template_str, variables)


def render_email(subject_template: str, body_template: str, variables: dict) -> tuple[str, str]:
    """Trả về (tiêu đề, nội dung HTML). Giá trị trong variables được tự thoát ký tự HTML."""
    if _HAS_JINJA2:
        try:
            subject = text_env.from_string(subject_template).render(**variables)
            body = html_env.from_string(body_template).render(**variables)
        except Exception as exc:
            raise RenderError(str(exc)) from exc
        return " ".join(subject.split()), body

    subject = _fallback_render(subject_template, variables, escape_html=False)
    body = _fallback_render(body_template, variables, escape_html=True)
    return " ".join(subject.split()), body