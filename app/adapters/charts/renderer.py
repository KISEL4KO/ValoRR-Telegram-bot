import re
from io import BytesIO
from typing import Any

import numpy as np
from matplotlib import font_manager as fm
from matplotlib import patheffects as pe
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.colors import to_rgba
from matplotlib.figure import Figure
from matplotlib.patches import Circle, Polygon, Rectangle

from app.domain.models import AgentStatsDoc

BG_COLOR = "#0F1923"
PANEL_COLOR = "#162432"
GRID_COLOR = "#243648"
TEXT_COLOR = "#ECE8E1"
MUTED_COLOR = "#8B97A4"
ACCENT_RED = "#FF4655"
ACCENT_CYAN = "#00E5FF"
ACCENT_GOLD = "#F5C542"
ACCENT_PURPLE = "#A855F7"

RANK_LABELS = {1: "E", 2: "D", 3: "C", 4: "B", 5: "A", 6: "S"}
RADAR_KEYS = [
    ("mobility", "Мобильность"),
    ("vision", "Вижн"),
    ("recon", "Разведка"),
    ("lockdown", "Локдаун"),
    ("disrupt", "Дизрапт\nи урон"),
]

# Палитра акцентов по рангам: (основной цвет, подсветка/фон пилюли, интенсивность свечения)
RANK_STYLES: dict[int, tuple[str, str, float]] = {
    6: (ACCENT_GOLD, "#3B3116", 1.00),   # S — золото, макс. акцент
    5: (ACCENT_RED, "#3B1B22", 0.85),    # A — фирменный красный
    4: (ACCENT_CYAN, "#12323D", 0.65),   # B — тактический циан
    3: (TEXT_COLOR, "#223242", 0.30),    # C — чистый светлый
    2: ("#94A3B8", "#1B2836", 0.14),     # D — приглушённый
    1: ("#64748B", "#16222E", 0.08),     # E — минимальный
}

# Тип плитки статистики: (заголовок, [(сегмент_текста, цвет), ...], подпись_снизу)
StatTile = tuple[str, list[tuple[str, str]], str | None]

ABILITY_TYPE_NAMES: dict[str, str] = {
    "passive": "пассивка",
    "basic": "обычная",
    "signature": "сигнатурная",
    "ultimate": "ультимейт",
}

ROLE_NAMES_RU: dict[str, str] = {
    "duelist": "Дуэлянт",
    "initiator": "Зачинщик",
    "controller": "Специалист",
    "sentinel": "Страж",
}


def localize_role(role: str | None) -> str | None:
    if not role:
        return None
    cleaned = role.strip()
    if not cleaned:
        return None
    return ROLE_NAMES_RU.get(cleaned.lower(), cleaned)


def _fmt_stat_num(value: Any) -> str:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return f"{value:g}".replace(".", ",")
    return str(value)


def _plural_ru(value: Any, one: str, few: str, many: str) -> str:
    if isinstance(value, float) and not value.is_integer():
        return few
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        n = abs(int(value)) % 100
        if 11 <= n <= 14:
            return many
        last = n % 10
        if last == 1:
            return one
        if 2 <= last <= 4:
            return few
        return many
    return many


def short_slot_key(ab: dict[str, Any]) -> str:
    raw_key = ab.get("keybind")
    if raw_key:
        key = str(raw_key).strip()
        if key.lower() == "passive":
            return "P"
        return key
    if str(ab.get("type") or "").lower() == "passive":
        return "P"
    return "★"


def _stat_tile_rows(tiles: list[StatTile]) -> list[list[StatTile]]:
    n = len(tiles)
    if n == 0:
        return []
    n_rows = (n + 3) // 4
    per_row = (n + n_rows - 1) // n_rows
    return [tiles[i : i + per_row] for i in range(0, n, per_row)]


def build_ability_stat_tiles(ability: dict[str, Any]) -> list[StatTile]:
    """Собирает компактные плитки параметров способности из словаря статистики."""
    tiles: list[StatTile] = []

    cost = ability.get("cost")
    ult_points = ability.get("ult_points")
    uses = ability.get("uses")
    uses_sub = (
        f"{_fmt_stat_num(uses)} {_plural_ru(uses, 'заряд', 'заряда', 'зарядов')}"
        if uses is not None and not isinstance(uses, bool)
        else None
    )

    if ult_points is not None and not isinstance(ult_points, bool):
        tiles.append(("Очки ульты", [(_fmt_stat_num(ult_points), ACCENT_GOLD)], uses_sub))
    elif cost == 0 and not isinstance(cost, bool):
        tiles.append(("Цена", [("Бесплатно", ACCENT_GOLD)], uses_sub))
    elif cost is not None and not isinstance(cost, bool):
        tiles.append(("Цена", [(_fmt_stat_num(cost), ACCENT_GOLD), (" кр.", MUTED_COLOR)], uses_sub))
    elif uses_sub is not None:
        tiles.append(("Заряды", [(_fmt_stat_num(uses), TEXT_COLOR)], None))

    recharge_kills = ability.get("recharge_kills")
    cooldown = ability.get("cooldown")
    if recharge_kills is not None and not isinstance(recharge_kills, bool):
        rk_label = f"{_fmt_stat_num(recharge_kills)} {_plural_ru(recharge_kills, 'убийство', 'убийства', 'убийств')}"
        cd_sub = (
            f"кулдаун {_fmt_stat_num(cooldown)} с"
            if cooldown is not None and not isinstance(cooldown, bool)
            else None
        )
        tiles.append(("Перезарядка", [(rk_label, TEXT_COLOR)], cd_sub))
    elif cooldown is not None and not isinstance(cooldown, bool):
        tiles.append(("Кулдаун", [(_fmt_stat_num(cooldown), ACCENT_RED), (" с", MUTED_COLOR)], None))

    extra_fields = [
        ("windup", "Задержка", TEXT_COLOR, " с"),
        ("max_cast_duration", "Макс. каст", TEXT_COLOR, " с"),
        ("duration", "Длительность", TEXT_COLOR, " с"),
        ("duration_PF", "Длит. (огонь)", TEXT_COLOR, " с"),
        ("duration_AF", "Длит. (альт.)", TEXT_COLOR, " с"),
        ("debuff", "Дебафф", TEXT_COLOR, " с"),
        ("damage_max", "Макс. урон", ACCENT_RED, " HP"),
        ("health", "Прочность", TEXT_COLOR, " HP"),
    ]
    for field, label, color, unit in extra_fields:
        val = ability.get(field)
        if val is None or isinstance(val, bool):
            continue
        tiles.append((label, [(_fmt_stat_num(val), color), (unit, MUTED_COLOR)], None))

    return tiles


def _hex_to_rgb(h: str) -> np.ndarray:
    h = h.lstrip("#")
    return np.array([int(h[i : i + 2], 16) / 255.0 for i in (0, 2, 4)], dtype=float)


def _pick_font(candidates: tuple[str, ...], fallback: str = "DejaVu Sans") -> str:
    installed = {f.name for f in fm.fontManager.ttflist}
    for name in candidates:
        if name in installed:
            return name
    return fallback


HEADER_FONT = _pick_font(("Oswald", "Roboto Condensed", "Liberation Sans Narrow", "DejaVu Sans"))
BODY_FONT = _pick_font(("Inter", "Roboto", "Liberation Sans", "DejaVu Sans"))


def _format_int(value: int | float) -> str:
    """Форматирует целое число с разделителем тысяч (1 000)."""
    return f"{int(round(value)):,}".replace(",", " ")


def _rank_style(value: int) -> tuple[str, str, float]:
    return RANK_STYLES.get(value, (MUTED_COLOR, "#16222E", 0.05))


def _rank_color(value: int) -> str:
    return _rank_style(value)[0]


def _parse_rich_words(text: str) -> list[tuple[str, bool, bool]]:
    """Парсит **...** из SQLite. Возвращает (word, is_bold, no_space_before)."""
    tokens: list[tuple[str, bool, bool]] = []
    punct_start = set(".,!?:;)")
    prev_ended_with_space = True

    for part in re.split(r"(\*\*.*?\*\*)", text.strip()):
        if not part:
            continue
        is_bold = part.startswith("**") and part.endswith("**") and len(part) > 4
        seg_text = part[2:-2] if is_bold else part

        for li, line in enumerate(seg_text.split("\n")):
            if li > 0:
                tokens.append(("\n", False, True))
                prev_ended_with_space = True
            if not line:
                continue
            starts_with_space = line[0].isspace()
            ends_with_space = line[-1].isspace()
            words = line.split()
            for wi, word in enumerate(words):
                tight = False
                if tokens and tokens[-1][0] != "\n":
                    if word[0] in punct_start:
                        tight = True
                    elif wi == 0 and not starts_with_space and not prev_ended_with_space:
                        tight = True
                tokens.append((word, is_bold, tight))
            prev_ended_with_space = ends_with_space if words else (prev_ended_with_space or starts_with_space)
    return tokens


def _wrap_rich_lines(
    tokens: list[tuple[str, bool, bool]],
    measure_fn,
    max_width_in: float,
    space_w_in: float,
) -> list[list[tuple[str, bool, float, bool]]]:
    lines: list[list[tuple[str, bool, float, bool]]] = [[]]
    cur_w = 0.0
    for word, is_bold, tight in tokens:
        if word == "\n":
            lines.append([])
            cur_w = 0.0
            continue
        w_in = measure_fn(word, is_bold)
        gap = 0.0 if (not lines[-1] or tight) else space_w_in
        if lines[-1] and not tight and cur_w + gap + w_in > max_width_in:
            lines.append([(word, is_bold, w_in, False)])
            cur_w = w_in
        else:
            lines[-1].append((word, is_bold, w_in, tight))
            cur_w += gap + w_in
    return lines


class MatplotlibChartRenderer:
    """Реализация ChartRendererPort на базе Matplotlib."""

    @staticmethod
    def _to_png(fig: Figure) -> bytes:
        buf = BytesIO()
        try:
            FigureCanvasAgg(fig).print_png(buf)
            return buf.getvalue()
        finally:
            fig.clear()

    @staticmethod
    def _draw_card_canvas(fig: Figure, fig_w: float, fig_h: float):
        """Создаёт полноразмерный фон карточки: радиальный градиент, дуги и верхняя полоса."""
        ax = fig.add_axes([0.0, 0.0, 1.0, 1.0], zorder=0)
        ax.set_xlim(0, fig_w)
        ax.set_ylim(0, fig_h)
        ax.axis("off")

        xs = np.linspace(0, fig_w, 350)
        ys = np.linspace(0, fig_h, 280)
        X, Y = np.meshgrid(xs, ys)
        dist = np.sqrt(
            ((X - fig_w * 0.80) / (fig_w * 0.85)) ** 2
            + ((Y - fig_h * 0.50) / (fig_h * 0.88)) ** 2
        )
        t_bg = np.clip(dist, 0.0, 1.0) ** 1.25
        bg_img = (1.0 - t_bg[..., None]) * _hex_to_rgb("#1E3346") + t_bg[..., None] * _hex_to_rgb("#0B131B")
        ax.imshow(bg_img, extent=[0, fig_w, 0, fig_h], origin="lower", aspect="auto", zorder=0)

        for r in (5.6, 7.0, 8.6):
            ax.add_patch(
                Circle(
                    (-4.2, fig_h * 0.22),
                    radius=r,
                    fill=False,
                    edgecolor="#A5CBEB",
                    alpha=0.075,
                    linewidth=1.1,
                    zorder=1,
                )
            )

        top_bar_h = 0.045
        ax.add_patch(
            Rectangle((0, fig_h - top_bar_h), fig_w, top_bar_h, facecolor=ACCENT_RED, edgecolor="none", zorder=2)
        )
        return ax

    @staticmethod
    def _draw_card_header(
        ax,
        renderer,
        dpi: int,
        fig_w: float,
        header_y: float,
        pad_x: float,
        title: str,
        role: str | None = None,
        right_text: str | None = None,
    ) -> None:
        """Шапка в едином стиле карточек: скошенная черта, имя агента, роль, опциональная подпись справа."""
        right_left_in = fig_w - pad_x
        if right_text:
            rt_txt = ax.text(
                fig_w - pad_x,
                header_y,
                right_text.upper(),
                color=MUTED_COLOR,
                fontsize=8.0,
                fontweight="bold",
                fontfamily=BODY_FONT,
                ha="right",
                va="center",
                alpha=0.88,
                zorder=4,
            )
            right_left_in = rt_txt.get_window_extent(renderer=renderer).x0 / dpi

        ax.add_patch(
            Polygon(
                [
                    (pad_x, header_y - 0.25),
                    (pad_x + 0.075, header_y - 0.25),
                    (pad_x + 0.135, header_y + 0.28),
                    (pad_x + 0.060, header_y + 0.28),
                ],
                closed=True,
                facecolor=ACCENT_RED,
                edgecolor="none",
                zorder=3,
            )
        )

        title_up = title.upper()
        title_fs = 34.0
        role_label = role.upper() if role else ""
        role_w_in = 0.0
        slant = 0.09
        if role_label:
            role_tmp = ax.text(0, 0, role_label, fontsize=9.2, fontweight="bold", fontfamily=BODY_FONT, alpha=0.0)
            role_tw = role_tmp.get_window_extent(renderer=renderer).width / dpi
            role_tmp.remove()
            role_w_in = role_tw + 0.34

        right_margin = (0.22 + role_w_in + slant + 0.22) if role_label else 0.24
        max_name_right = right_left_in - right_margin
        while title_fs > 22.0:
            t_probe = ax.text(
                pad_x + 0.25,
                header_y,
                title_up,
                fontsize=title_fs,
                fontweight="bold",
                fontfamily=HEADER_FONT,
                ha="left",
                va="center",
                alpha=0.0,
            )
            probe_x1 = t_probe.get_window_extent(renderer=renderer).x1 / dpi
            t_probe.remove()
            if probe_x1 <= max_name_right:
                break
            title_fs -= 2.0

        name_txt = ax.text(
            pad_x + 0.25,
            header_y,
            title_up,
            color=ACCENT_GOLD,
            fontsize=title_fs,
            fontweight="bold",
            fontfamily=HEADER_FONT,
            ha="left",
            va="center",
            zorder=4,
        )
        name_right_in = name_txt.get_window_extent(renderer=renderer).x1 / dpi

        if role_label:
            role_x = name_right_in + 0.20
            role_h_in = 0.29
            role_y0 = header_y - role_h_in / 2.0
            ax.add_patch(
                Polygon(
                    [
                        (role_x, role_y0),
                        (role_x + role_w_in, role_y0),
                        (role_x + role_w_in + slant, role_y0 + role_h_in),
                        (role_x + slant, role_y0 + role_h_in),
                    ],
                    closed=True,
                    facecolor=PANEL_COLOR,
                    edgecolor=GRID_COLOR,
                    linewidth=1.1,
                    zorder=4,
                )
            )
            ax.text(
                role_x + (role_w_in + slant) / 2.0,
                header_y - 0.004,
                role_label,
                color=TEXT_COLOR,
                fontsize=9.2,
                fontweight="bold",
                fontfamily=BODY_FONT,
                ha="center",
                va="center",
                zorder=5,
            )

    @staticmethod
    def _draw_soft_divider(ax, x0: float, x1: float, y: float) -> None:
        u = np.linspace(-1.0, 1.0, 220)
        div_rgba = np.zeros((2, 220, 4), dtype=float)
        div_rgba[..., :3] = _hex_to_rgb(TEXT_COLOR)
        div_rgba[..., 3] = np.clip(1.0 - np.abs(u) ** 2.6, 0.0, 1.0) * 0.42
        ax.imshow(
            div_rgba,
            extent=[x0, x1, y - 0.008, y + 0.008],
            origin="lower",
            aspect="auto",
            zorder=3,
        )

    @staticmethod
    def _draw_stat_tiles(
        ax,
        renderer,
        dpi: int,
        x0: float,
        content_w: float,
        tile_top: float,
        tile_h: float,
        tiles: list[StatTile],
        tile_row_gap: float = 0.16,
    ) -> None:
        tile_gap = 0.16
        rows = _stat_tile_rows(tiles)

        def _fit_text_fs(text: str, start_fs: float, min_fs: float, max_w: float, bold: bool) -> float:
            fs = start_fs
            while fs > min_fs:
                tmp = ax.text(
                    0, 0, text,
                    fontsize=fs,
                    fontweight="bold" if bold else "normal",
                    fontfamily=BODY_FONT,
                    alpha=0.0,
                )
                w = tmp.get_window_extent(renderer=renderer).width / dpi
                tmp.remove()
                if w <= max_w:
                    return fs
                fs = round(fs - 0.4, 2)
            return min_fs

        def _measure_segments(segments: list[tuple[str, str]], fs: float) -> list[float]:
            widths = []
            for seg_text, _ in segments:
                tmp = ax.text(0, 0, seg_text, fontsize=fs, fontweight="bold", fontfamily=BODY_FONT, alpha=0.0)
                widths.append(tmp.get_window_extent(renderer=renderer).width / dpi)
                tmp.remove()
            return widths

        for row_idx, row in enumerate(rows):
            row_top = tile_top - row_idx * (tile_h + tile_row_gap)
            row_bottom = row_top - tile_h
            n_tiles = len(row)
            tile_w = (content_w - tile_gap * (n_tiles - 1)) / n_tiles
            max_text_w = max(0.3, tile_w - 0.18)

            for i, (label, segments, sublabel) in enumerate(row):
                tx = x0 + i * (tile_w + tile_gap)
                ax.add_patch(
                    Rectangle(
                        (tx, row_bottom),
                        tile_w,
                        tile_h,
                        facecolor=PANEL_COLOR,
                        edgecolor=GRID_COLOR,
                        linewidth=1.0,
                        alpha=0.88,
                        zorder=2,
                    )
                )
                if any(c == ACCENT_RED for _, c in segments):
                    accent_top = ACCENT_RED
                elif any(c == ACCENT_GOLD for _, c in segments):
                    accent_top = ACCENT_GOLD
                else:
                    accent_top = "#3C556E"

                ax.add_patch(
                    Rectangle((tx, row_top - 0.036), tile_w, 0.036, facecolor=accent_top, edgecolor="none", zorder=3)
                )

                label_up = label.upper()
                label_fs = _fit_text_fs(label_up, 8.5, 6.6, max_text_w, bold=True)
                ax.text(
                    tx + tile_w / 2.0,
                    row_top - 0.25,
                    label_up,
                    color=MUTED_COLOR,
                    fontsize=label_fs,
                    fontweight="bold",
                    fontfamily=BODY_FONT,
                    ha="center",
                    va="center",
                    zorder=4,
                )

                val_fs = 15.0 if sum(len(s) for s, _ in segments) <= 12 else 13.5
                seg_widths = _measure_segments(segments, val_fs)
                while sum(seg_widths) > max_text_w and val_fs > 8.5:
                    val_fs = round(val_fs - 0.5, 2)
                    seg_widths = _measure_segments(segments, val_fs)

                sx = tx + (tile_w - sum(seg_widths)) / 2.0
                val_y = row_bottom + (0.50 if sublabel else 0.44)
                for (seg_text, seg_color), sw in zip(segments, seg_widths):
                    ax.text(
                        sx,
                        val_y,
                        seg_text,
                        color=seg_color,
                        fontsize=val_fs,
                        fontweight="bold",
                        fontfamily=BODY_FONT,
                        ha="left",
                        va="center",
                        zorder=4,
                    )
                    sx += sw

                if sublabel:
                    sub_fs = _fit_text_fs(sublabel, 7.6, 6.2, max_text_w, bold=False)
                    ax.text(
                        tx + tile_w / 2.0,
                        row_bottom + 0.19,
                        sublabel,
                        color=MUTED_COLOR,
                        fontsize=sub_fs,
                        fontfamily=BODY_FONT,
                        ha="center",
                        va="center",
                        alpha=0.86,
                        zorder=4,
                    )

    @staticmethod
    def _draw_card_footer(
        ax,
        fig_w: float,
        pad_x: float,
        footer_y: float,
        left_text: str | None = None,
        right_text: str = "ValoRR™",
    ) -> None:
        if left_text:
            ax.text(
                pad_x,
                footer_y,
                left_text,
                color=MUTED_COLOR,
                fontsize=7.6,
                fontfamily=BODY_FONT,
                ha="left",
                va="center",
                alpha=0.72,
                zorder=4,
            )
        ax.text(
            fig_w - pad_x,
            footer_y,
            right_text,
            color=MUTED_COLOR,
            fontsize=7.6,
            fontweight="bold",
            fontfamily=BODY_FONT,
            ha="right",
            va="center",
            alpha=0.72,
            zorder=4,
        )

    @staticmethod
    def _draw_header_banner(
        fig: Figure,
        title: str,
        subtitle: str | None = None,
    ) -> float:
        """Рисует верхнюю плашку в стиле Valorant (сохранено для render_ability_timings)."""
        fig_w, fig_h = fig.get_size_inches()
        canvas = FigureCanvasAgg(fig)
        renderer = canvas.get_renderer()

        banner_h_in = 0.48
        top_pad_in = 0.08
        slant_in = banner_h_in * 0.45
        left_pad_in = 0.24
        right_pad_in = 0.34

        y_top = 1.0 - top_pad_in / fig_h
        y_bot = 1.0 - (top_pad_in + banner_h_in) / fig_h
        y_mid = (y_top + y_bot) / 2.0

        text_obj = fig.text(
            left_pad_in / fig_w,
            y_mid,
            title.upper(),
            color=BG_COLOR,
            fontsize=15.5,
            fontweight="bold",
            ha="left",
            va="center",
            zorder=10,
        )
        bbox = text_obj.get_window_extent(renderer=renderer)
        text_w_in = bbox.width / fig.dpi

        badge_top_w_in = max(1.65, left_pad_in + text_w_in + right_pad_in)
        poly_verts = [
            (0.0, y_top),
            (badge_top_w_in / fig_w, y_top),
            ((badge_top_w_in + slant_in) / fig_w, y_bot),
            (0.0, y_bot),
        ]
        badge = Polygon(
            poly_verts,
            closed=True,
            transform=fig.transFigure,
            facecolor=ACCENT_RED,
            edgecolor="none",
            zorder=9,
            clip_on=False,
        )
        fig.add_artist(badge)

        if subtitle:
            sub_x = (badge_top_w_in + slant_in + 0.22) / fig_w
            fig.text(
                sub_x,
                y_mid,
                subtitle.upper(),
                color=TEXT_COLOR,
                fontsize=11.5,
                fontweight="bold",
                ha="left",
                va="center",
                zorder=10,
            )

        return y_bot

    @staticmethod
    def _draw_rank_badge(
        ax,
        x_anchor: float,
        y_center: float,
        rank_char: str,
        val: int,
        align: str = "center",
    ) -> None:
        """Рисует скошенную плашку «РАНГ X» с подсветкой по уровню ранга."""
        fg_col, bg_tint, glow_strength = _rank_style(val)

        pill_w = 2.18
        pill_h = 0.72
        slant = 0.20

        if align == "left":
            x0 = x_anchor
        elif align == "right":
            x0 = x_anchor - (pill_w + slant)
        else:
            x0 = x_anchor - (pill_w + slant) / 2.0
        y0 = y_center - pill_h / 2.0

        def _slant_poly(pad: float = 0.0) -> list[tuple[float, float]]:
            return [
                (x0 - pad, y0 - pad),
                (x0 + pill_w + pad, y0 - pad),
                (x0 + pill_w + slant + pad, y0 + pill_h + pad),
                (x0 + slant - pad, y0 + pill_h + pad),
            ]

        if glow_strength >= 0.55:
            for pad, mult_a in ((0.18, 0.08), (0.09, 0.16)):
                ax.add_patch(
                    Polygon(
                        _slant_poly(pad),
                        closed=True,
                        facecolor=fg_col,
                        edgecolor="none",
                        alpha=mult_a * glow_strength,
                        clip_on=False,
                        zorder=6,
                    )
                )

        ax.add_patch(
            Polygon(
                _slant_poly(0.0),
                closed=True,
                facecolor=bg_tint,
                edgecolor=fg_col if glow_strength >= 0.30 else "#2E4357",
                linewidth=1.35 if val >= 5 else (1.1 if val == 4 else 0.9),
                alpha=0.94,
                clip_on=False,
                zorder=7,
            )
        )

        if val >= 4:
            strip_w = 0.13
            ax.add_patch(
                Polygon(
                    [
                        (x0, y0),
                        (x0 + strip_w, y0),
                        (x0 + strip_w + slant, y0 + pill_h),
                        (x0 + slant, y0 + pill_h),
                    ],
                    closed=True,
                    facecolor=fg_col,
                    edgecolor="none",
                    clip_on=False,
                    zorder=8,
                )
            )

        cx = x0 + (pill_w + slant) / 2.0 + (0.07 if val >= 4 else 0.0)
        ax.text(
            cx - 0.24,
            y_center - 0.015,
            "РАНГ",
            color="#CFD9E2" if val >= 5 else MUTED_COLOR,
            fontsize=7.3,
            fontweight="bold",
            fontfamily=BODY_FONT,
            ha="center",
            va="center",
            clip_on=False,
            zorder=9,
        )
        stroke = (
            [pe.withStroke(linewidth=3.2, foreground=to_rgba(fg_col, 0.32))]
            if val >= 5
            else ([pe.withStroke(linewidth=2.0, foreground=to_rgba(fg_col, 0.22))] if val == 4 else [])
        )
        ax.text(
            cx + 0.56,
            y_center - 0.01,
            rank_char,
            color=fg_col,
            fontsize=11.0,
            fontweight="bold",
            fontfamily=HEADER_FONT,
            ha="center",
            va="center",
            path_effects=stroke,
            clip_on=False,
            zorder=9,
        )

    @staticmethod
    def _draw_jojo_radar(ax, radar: dict[str, int]) -> None:
        values = [max(0, min(6, int(radar.get(k, 1)))) for k, _ in RADAR_KEYS]
        labels = [lbl for _, lbl in RADAR_KEYS]
        n = len(labels)

        angles = np.pi / 2 - np.linspace(0, 2 * np.pi, n, endpoint=False)
        angles_closed = np.append(angles, angles[0])
        cos_c = np.cos(angles_closed)
        sin_c = np.sin(angles_closed)

        ax.set_facecolor("none")
        ax.set_aspect("equal")
        ax.axis("off")

        # Атмосферное мягкое свечение позади центра радара
        gx = np.linspace(-7.4, 7.4, 240)
        gy = np.linspace(-7.4, 7.4, 240)
        GX, GY = np.meshgrid(gx, gy)
        gr = np.sqrt(GX**2 + GY**2)
        glow_rgba = np.zeros((*GX.shape, 4), dtype=float)
        glow_rgba[..., :3] = _hex_to_rgb(ACCENT_RED)
        glow_rgba[..., 3] = np.exp(-((gr / 4.4) ** 2)) * 0.10
        ax.imshow(
            glow_rgba,
            extent=[-7.4, 7.4, -7.4, 7.4],
            origin="lower",
            aspect="equal",
            zorder=-1,
        )

        # Подложка пятиугольника для контраста над дугами фона
        ax.fill(6.0 * cos_c, 6.0 * sin_c, color=PANEL_COLOR, alpha=0.66, zorder=0)
        ax.fill(3.0 * cos_c, 3.0 * sin_c, color="#0B131C", alpha=0.38, zorder=0.5)

        # Концентрическая сетка (E..S): внешний контур стальной, чтобы не спорить с красным полигоном
        for level in range(1, 7):
            is_outer = level == 6
            if is_outer:
                ax.plot(
                    level * cos_c,
                    level * sin_c,
                    color="#4C6B8A",
                    linewidth=4.6,
                    alpha=0.14,
                    solid_joinstyle="miter",
                    zorder=1.7,
                )
            ax.plot(
                level * cos_c,
                level * sin_c,
                color="#5B7A99" if is_outer else "#2A3E53",
                linewidth=1.8 if is_outer else (1.05 if level == 3 else 0.8),
                alpha=0.92 if is_outer else (0.88 if level == 3 else 0.62),
                linestyle="-" if level != 3 else "--",
                solid_joinstyle="miter",
                zorder=2 if is_outer else 1,
            )

        # Лучи из центра + акцентная подсветка лучей и уголков-индикаторов в цвет ранга
        for a, val in zip(angles, values):
            fg_col, _, glow_strength = _rank_style(val)
            ax.plot(
                [0.0, 6.0 * np.cos(a)],
                [0.0, 6.0 * np.sin(a)],
                color="#334B63",
                linewidth=0.95,
                alpha=0.72,
                zorder=1,
            )
            if val >= 4:
                ax.plot(
                    [0.0, val * np.cos(a)],
                    [0.0, val * np.sin(a)],
                    color=fg_col,
                    linewidth=3.8,
                    alpha=0.16 * glow_strength,
                    solid_capstyle="round",
                    zorder=2.4,
                )
                ax.plot(
                    [0.0, val * np.cos(a)],
                    [0.0, val * np.sin(a)],
                    color=fg_col,
                    linewidth=1.35,
                    alpha=0.58 * glow_strength,
                    zorder=2.6,
                )

            tip_x, tip_y = 6.0 * np.cos(a), 6.0 * np.sin(a)
            for d_angle in (-2 * np.pi / n, 2 * np.pi / n):
                edge_x = 6.0 * np.cos(a + d_angle)
                edge_y = 6.0 * np.sin(a + d_angle)
                frac = 0.14
                seg_x = tip_x + (edge_x - tip_x) * frac
                seg_y = tip_y + (edge_y - tip_y) * frac
                if val >= 4:
                    ax.plot(
                        [tip_x, seg_x],
                        [tip_y, seg_y],
                        color=fg_col,
                        linewidth=5.0,
                        alpha=0.22 * glow_strength,
                        solid_capstyle="round",
                        zorder=2.5,
                    )
                ax.plot(
                    [tip_x, seg_x],
                    [tip_y, seg_y],
                    color=fg_col if val >= 3 else "#4E6882",
                    linewidth=2.2 if val >= 5 else 1.8,
                    alpha=0.95 if val >= 4 else 0.72,
                    solid_capstyle="round",
                    zorder=2.8,
                )

        ax.scatter([0.0], [0.0], s=18, color="#4B6682", zorder=1.6)

        # Полигон статов с радиальной градиентной подсветкой
        pts_x = np.array(values, dtype=float) * np.cos(angles)
        pts_y = np.array(values, dtype=float) * np.sin(angles)
        poly_x = np.append(pts_x, pts_x[0])
        poly_y = np.append(pts_y, pts_y[0])

        stat_patch = Polygon(
            np.column_stack([pts_x, pts_y]),
            closed=True,
            facecolor="none",
            edgecolor="none",
            zorder=3,
        )
        ax.add_patch(stat_patch)

        px = np.linspace(-6.2, 6.2, 220)
        py = np.linspace(-6.2, 6.2, 220)
        PX, PY = np.meshgrid(px, py)
        pr = np.clip(np.sqrt(PX**2 + PY**2) / 5.8, 0.0, 1.0)
        poly_rgba = np.zeros((*PX.shape, 4), dtype=float)
        c_inner = _hex_to_rgb("#8C2232")
        c_outer = _hex_to_rgb(ACCENT_RED)
        poly_rgba[..., :3] = (1.0 - pr[..., None]) * c_inner + pr[..., None] * c_outer
        poly_rgba[..., 3] = 0.24 + 0.26 * (pr**1.25)
        grad_artist = ax.imshow(
            poly_rgba,
            extent=[-6.2, 6.2, -6.2, 6.2],
            origin="lower",
            aspect="equal",
            zorder=3.1,
        )
        grad_artist.set_clip_path(stat_patch)

        for lw, alpha in ((10.0, 0.09), (5.5, 0.20)):
            ax.plot(
                poly_x,
                poly_y,
                color=ACCENT_RED,
                linewidth=lw,
                alpha=alpha,
                solid_joinstyle="round",
                zorder=3.6,
            )
        ax.plot(
            poly_x,
            poly_y,
            color=ACCENT_RED,
            linewidth=2.45,
            solid_joinstyle="round",
            zorder=4,
        )

        # Маркеры вершин с подсветкой по уровню ранга
        for x_pt, y_pt, val in zip(pts_x, pts_y, values):
            fg_col, _, _ = _rank_style(val)
            if val >= 6:
                ax.scatter([x_pt], [y_pt], s=360, facecolor=fg_col, edgecolor="none", alpha=0.14, zorder=4.3)
                ax.scatter([x_pt], [y_pt], s=195, facecolor=fg_col, edgecolor="none", alpha=0.26, zorder=4.5)
                ax.scatter(
                    [x_pt],
                    [y_pt],
                    s=160,
                    marker="D",
                    facecolor="none",
                    edgecolor=fg_col,
                    linewidths=0.95,
                    alpha=0.65,
                    zorder=4.8,
                )
            elif val >= 5:
                ax.scatter([x_pt], [y_pt], s=260, facecolor=fg_col, edgecolor="none", alpha=0.18, zorder=4.4)
                ax.scatter([x_pt], [y_pt], s=155, facecolor=fg_col, edgecolor="none", alpha=0.28, zorder=4.6)
            elif val == 4:
                ax.scatter([x_pt], [y_pt], s=190, facecolor=fg_col, edgecolor="none", alpha=0.22, zorder=4.5)

            ax.scatter(
                [x_pt],
                [y_pt],
                s=92 if val >= 6 else (78 if val >= 4 else 62),
                facecolor=BG_COLOR,
                edgecolor=fg_col,
                linewidths=2.4 if val >= 5 else 2.0,
                zorder=5,
            )

        # Метки шкалы E..S
        stroke = [pe.withStroke(linewidth=2.8, foreground="#0B131C")]
        for r, letter in RANK_LABELS.items():
            y_tick = r - 0.16 if r < 6 else r - 0.28
            ax.text(
                0.56,
                y_tick,
                letter,
                color=_rank_color(r) if r >= 5 else MUTED_COLOR,
                fontsize=7.6,
                fontweight="bold",
                fontfamily=BODY_FONT,
                ha="left",
                va="center",
                path_effects=stroke,
                zorder=6,
            )

        # Подписи осей + акцентные плашки «РАНГ X» с запасом воздуха вокруг ореола S
        for idx, (angle, label, val) in enumerate(zip(angles, labels, values)):
            rank_char = RANK_LABELS.get(val, "—")
            r_label = 6.72
            x = r_label * np.cos(angle)
            y = r_label * np.sin(angle)
            title_color = TEXT_COLOR if val >= 3 else "#B0BCC8"

            if idx == 0:  # верхняя ось (Мобильность)
                ax.text(
                    0.0,
                    7.82,
                    label.upper(),
                    color=title_color,
                    fontsize=10.0,
                    fontweight="bold",
                    fontfamily=BODY_FONT,
                    ha="center",
                    va="bottom",
                    clip_on=False,
                )
                MatplotlibChartRenderer._draw_rank_badge(ax, 0.0, 7.22, rank_char, val, align="center")

            elif idx == 1:  # правая верхняя (Вижн)
                ax.text(
                    x + 0.34,
                    y + 0.34,
                    label.upper(),
                    color=title_color,
                    fontsize=10.0,
                    fontweight="bold",
                    fontfamily=BODY_FONT,
                    ha="left",
                    va="bottom",
                    clip_on=False,
                )
                MatplotlibChartRenderer._draw_rank_badge(ax, x + 0.24, y - 0.26, rank_char, val, align="left")

            elif idx == 2:  # правая нижняя (Разведка)
                ax.text(
                    x + 0.24,
                    y + 0.02,
                    label.upper(),
                    color=title_color,
                    fontsize=10.0,
                    fontweight="bold",
                    fontfamily=BODY_FONT,
                    ha="left",
                    va="top",
                    clip_on=False,
                )
                MatplotlibChartRenderer._draw_rank_badge(ax, x + 0.14, y - 0.88, rank_char, val, align="left")

            elif idx == 3:  # левая нижняя (Локдаун)
                ax.text(
                    x - 0.24,
                    y + 0.02,
                    label.upper(),
                    color=title_color,
                    fontsize=10.0,
                    fontweight="bold",
                    fontfamily=BODY_FONT,
                    ha="right",
                    va="top",
                    clip_on=False,
                )
                MatplotlibChartRenderer._draw_rank_badge(ax, x - 0.22, y - 0.88, rank_char, val, align="right")

            else:  # левая верхняя (Дизрапт и урон)
                ax.text(
                    x - 0.34,
                    y + 0.32,
                    label.upper(),
                    color=title_color,
                    fontsize=10.0,
                    fontweight="bold",
                    fontfamily=BODY_FONT,
                    ha="right",
                    va="bottom",
                    multialignment="right",
                    linespacing=1.18,
                    clip_on=False,
                )
                MatplotlibChartRenderer._draw_rank_badge(ax, x - 0.32, y - 0.28, rank_char, val, align="right")

        ax.set_xlim(-9.65, 9.65)
        ax.set_ylim(-6.70, 8.58)

    def render_agent_radar(
        self,
        agent_name: str,
        doc: AgentStatsDoc,
        buy_cost: int = 0,
        avg_buy_cost: float | None = None,
        game_version: str | None = None,
    ) -> bytes:
        """Карточка JoJo-радара без нижних плиток: крупный радар, акценты рангов, водяной знак."""
        fig_w = 7.0
        dpi = 160
        pad_x = 0.50

        header_pad_top = 0.70
        div_gap_from_header = 0.40
        radar_top_gap = 0.14
        radar_h_in = 5.14
        footer_gap = 0.26
        footer_pad_bottom = 0.22

        fig_h = (
            header_pad_top
            + div_gap_from_header
            + radar_top_gap
            + radar_h_in
            + footer_gap
            + footer_pad_bottom
        )

        fig = Figure(figsize=(fig_w, fig_h), dpi=dpi, facecolor=BG_COLOR)
        canvas = FigureCanvasAgg(fig)
        renderer = canvas.get_renderer()

        ax_bg = self._draw_card_canvas(fig, fig_w, fig_h)

        header_y = fig_h - header_pad_top
        right_label = f"ВЕРСИЯ {game_version}" if game_version else None
        self._draw_card_header(
            ax_bg,
            renderer,
            dpi,
            fig_w,
            header_y,
            pad_x,
            agent_name,
            role=localize_role(doc.role),
            right_text=right_label,
        )

        div_y = header_y - div_gap_from_header
        self._draw_soft_divider(ax_bg, pad_x, fig_w - pad_x, div_y)

        radar_pad_x = 0.18
        radar_w_in = fig_w - 2 * radar_pad_x
        radar_top_y = div_y - radar_top_gap
        radar_bottom_y = radar_top_y - radar_h_in
        ax_radar = fig.add_axes(
            [
                radar_pad_x / fig_w,
                radar_bottom_y / fig_h,
                radar_w_in / fig_w,
                radar_h_in / fig_h,
            ],
            zorder=3,
        )
        self._draw_jojo_radar(ax_radar, doc.radar)

        self._draw_card_footer(ax_bg, fig_w, pad_x, footer_pad_bottom, left_text=None)

        return self._to_png(fig)

    def render_ability_timings(
        self,
        agent_name: str,
        ability: dict[str, Any],
    ) -> bytes | None:
        field_map = [
            ("windup", "Задержка", TEXT_COLOR),
            ("max_cast_duration", "Макс. каст", TEXT_COLOR),
            ("duration", "Длительность", TEXT_COLOR),
            ("duration_PF", "Длит. (огонь)", TEXT_COLOR),
            ("duration_AF", "Длит. (альт.)", TEXT_COLOR),
            ("debuff", "Дебафф", TEXT_COLOR),
            ("cooldown", "Кулдаун", ACCENT_RED),
        ]
        metrics = [
            (label, float(val), color)
            for key, label, color in field_map
            if isinstance((val := ability.get(key)), (int, float)) and val > 0
        ]
        if not metrics:
            return None

        n_rows = len(metrics)
        fig_w = 7.0
        header_space_in = 1.18
        panel_pad_in = 0.22
        row_h_in = 0.56
        bottom_pad_in = 0.34
        axes_h_in = n_rows * row_h_in + 2 * panel_pad_in
        fig_h = header_space_in + axes_h_in + bottom_pad_in

        fig = Figure(figsize=(fig_w, fig_h), dpi=140, facecolor=BG_COLOR)
        banner_bottom = self._draw_header_banner(fig, agent_name)

        left_in = 1.65
        right_in = 0.42
        ax_left = left_in / fig_w
        ax_width = (fig_w - left_in - right_in) / fig_w
        ax_bottom = bottom_pad_in / fig_h
        ax_height = axes_h_in / fig_h

        ax = fig.add_axes([ax_left, ax_bottom, ax_width, ax_height])
        ax.set_facecolor(PANEL_COLOR)

        for spine in ax.spines.values():
            spine.set_visible(False)

        names = [m[0] for m in metrics]
        vals = [m[1] for m in metrics]
        cols = [m[2] for m in metrics]
        y_pos = np.arange(n_rows)

        max_v = max(vals)
        track_max = max_v * 1.18
        x_lim = track_max * 1.09

        ax.barh(y_pos, [track_max] * n_rows, color=BG_COLOR, height=0.52, zorder=1)
        ax.barh(y_pos, vals, color=cols, height=0.52, zorder=2)

        ax.set_yticks(y_pos)
        ax.set_yticklabels(names, color=TEXT_COLOR, fontsize=10, fontweight="bold")
        ax.tick_params(axis="y", length=0, pad=12)
        ax.set_xticks([])
        ax.set_xlim(0, x_lim)
        ax.set_ylim(n_rows - 0.5 + 0.38, -0.5 - 0.38)

        key = ability.get("keybind") or "★"
        raw_name = str(ability.get("name", "?"))
        ab_name = raw_name[:1].upper() + raw_name[1:] if raw_name else "?"
        subtitle_y = min(ax_bottom + ax_height + 0.14 / fig_h, banner_bottom - 0.14 / fig_h)
        fig.text(
            ax_left,
            subtitle_y,
            f"ВРЕМЕННЫЕ ПАРАМЕТРЫ · [{key}] {ab_name}",
            color=MUTED_COLOR,
            fontsize=9.5,
            fontweight="bold",
            ha="left",
            va="bottom",
        )

        return self._to_png(fig)

    def render_ability_card(
        self,
        agent_name: str,
        agent_role: str,
        game_version: str,
        slot_code: str,
        active_key: str,
        slot_keys: list[str],
        ability_name: str,
        ability_desc: str,
        stat_tiles: list[StatTile] | None = None,
    ) -> bytes:
        """Карточка способности на базе Matplotlib + NumPy без иконок и новых зависимостей."""
        tiles = stat_tiles or []
        fig_w = 7.0
        dpi = 160
        pad_x = 0.52
        content_w = fig_w - 2 * pad_x

        desc_fs = 11.2
        line_step = 0.295
        space_w_in = 0.056

        probe_fig = Figure(figsize=(fig_w, 4.0), dpi=dpi)
        probe_canvas = FigureCanvasAgg(probe_fig)
        probe_renderer = probe_canvas.get_renderer()
        probe_ax = probe_fig.add_axes([0.0, 0.0, 1.0, 1.0])
        probe_ax.set_xlim(0, fig_w)
        probe_ax.set_ylim(0, 4.0)
        probe_ax.axis("off")

        def _measure_word(word: str, is_bold: bool) -> float:
            t = probe_ax.text(
                0,
                0,
                word,
                fontsize=desc_fs,
                fontweight="bold" if is_bold else "normal",
                fontfamily=BODY_FONT,
                alpha=0.0,
            )
            w = t.get_window_extent(renderer=probe_renderer).width / dpi
            t.remove()
            return w

        tokens = _parse_rich_words(ability_desc)
        wrapped = _wrap_rich_lines(tokens, _measure_word, content_w, space_w_in)
        probe_fig.clear()

        header_pad_top = 0.80
        tab_offset_from_header = 0.56
        tab_h = 0.50
        div_gap_top = 0.30
        title_gap_below_div = 0.38
        desc_gap_below_title = 0.38
        desc_block_h = max(0, len(wrapped) - 1) * line_step + 0.16
        tiles_gap_below_desc = 0.38
        tile_h = 1.08
        tile_row_gap = 0.16
        tile_rows = _stat_tile_rows(tiles)
        if tile_rows:
            n_tr = len(tile_rows)
            tiles_section_h = tiles_gap_below_desc + n_tr * tile_h + (n_tr - 1) * tile_row_gap
        else:
            tiles_section_h = 0.0
        footer_gap_below_tiles = 0.36
        footer_pad_bottom = 0.28

        fig_h = (
            header_pad_top
            + tab_offset_from_header
            + tab_h
            + div_gap_top
            + title_gap_below_div
            + desc_gap_below_title
            + desc_block_h
            + tiles_section_h
            + footer_gap_below_tiles
            + footer_pad_bottom
        )

        fig = Figure(figsize=(fig_w, fig_h), dpi=dpi, facecolor=BG_COLOR)
        canvas = FigureCanvasAgg(fig)
        renderer = canvas.get_renderer()

        ax = self._draw_card_canvas(fig, fig_w, fig_h)

        header_y = fig_h - header_pad_top
        self._draw_card_header(
            ax,
            renderer,
            dpi,
            fig_w,
            header_y,
            pad_x,
            agent_name,
            role=localize_role(agent_role),
            right_text=f"ВЕРСИЯ {game_version}" if game_version else None,
        )

        tab_top = header_y - tab_offset_from_header
        if slot_keys:
            tab_gap = 0.09
            n_tabs = len(slot_keys)
            tab_w = (content_w - tab_gap * (n_tabs - 1)) / n_tabs

            for i, key in enumerate(slot_keys):
                x0 = pad_x + i * (tab_w + tab_gap)
                is_active = key.upper() == active_key.upper()
                if is_active:
                    g_t = np.linspace(0.0, 1.0, 64)[:, None]
                    tab_img = (1.0 - g_t) * _hex_to_rgb("#243A4E") + g_t * _hex_to_rgb("#486985")
                    tab_img = np.broadcast_to(tab_img[:, None, :], (64, 4, 3)).copy()
                    ax.imshow(
                        tab_img,
                        extent=[x0, x0 + tab_w, tab_top - tab_h, tab_top],
                        origin="lower",
                        aspect="auto",
                        alpha=0.94,
                        zorder=2,
                    )
                    ax.add_patch(
                        Rectangle((x0, tab_top - 0.045), tab_w, 0.045, facecolor=TEXT_COLOR, edgecolor="none", zorder=4)
                    )
                    ax.add_patch(
                        Rectangle((x0, tab_top - tab_h), tab_w, 0.025, facecolor=ACCENT_RED, edgecolor="none", zorder=4)
                    )
                    ax.text(
                        x0 + tab_w / 2.0,
                        tab_top - tab_h / 2.0 - 0.008,
                        key.upper(),
                        color=TEXT_COLOR,
                        fontsize=13.0 if len(key) <= 2 else 10.5,
                        fontweight="bold",
                        fontfamily=BODY_FONT,
                        ha="center",
                        va="center",
                        zorder=5,
                    )
                else:
                    ax.add_patch(
                        Rectangle(
                            (x0, tab_top - tab_h),
                            tab_w,
                            tab_h,
                            facecolor=PANEL_COLOR,
                            edgecolor=GRID_COLOR,
                            linewidth=0.9,
                            alpha=0.72,
                            zorder=2,
                        )
                    )
                    ax.text(
                        x0 + tab_w / 2.0,
                        tab_top - tab_h / 2.0,
                        key.upper(),
                        color=MUTED_COLOR,
                        fontsize=11.5 if len(key) <= 2 else 9.8,
                        fontweight="bold",
                        fontfamily=BODY_FONT,
                        ha="center",
                        va="center",
                        zorder=5,
                    )

        div_y = tab_top - tab_h - div_gap_top
        self._draw_soft_divider(ax, pad_x, fig_w - pad_x, div_y)

        ab_title_y = div_y - title_gap_below_div
        ax.text(
            pad_x,
            ab_title_y,
            ability_name.upper(),
            color=TEXT_COLOR,
            fontsize=15.5,
            fontweight="bold",
            fontfamily=BODY_FONT,
            ha="left",
            va="center",
            zorder=5,
        )

        desc_start_y = ab_title_y - desc_gap_below_title
        for row_idx, line in enumerate(wrapped):
            y_row = desc_start_y - row_idx * line_step
            x_cur = pad_x
            for col_idx, (word, is_bold, _, tight) in enumerate(line):
                if col_idx > 0 and not tight:
                    x_cur += space_w_in
                t_word = ax.text(
                    x_cur,
                    y_row,
                    word,
                    color=TEXT_COLOR if is_bold else "#CFD9E2",
                    fontsize=desc_fs,
                    fontweight="bold" if is_bold else "normal",
                    fontfamily=BODY_FONT,
                    ha="left",
                    va="center",
                    zorder=5,
                )
                actual_w = t_word.get_window_extent(renderer=renderer).width / dpi
                x_cur += actual_w + (0.010 if tight else 0.0)

        desc_bottom_y = desc_start_y - max(0, len(wrapped) - 1) * line_step - 0.16

        if tiles:
            tile_top = desc_bottom_y - tiles_gap_below_desc
            self._draw_stat_tiles(ax, renderer, dpi, pad_x, content_w, tile_top, tile_h, tiles, tile_row_gap=tile_row_gap)

        self._draw_card_footer(ax, fig_w, pad_x, footer_pad_bottom, f"СЛОТ: {slot_code.upper()} ({active_key.upper()})")

        return self._to_png(fig)

    def render_ability_detail_card(
        self,
        agent_name: str,
        agent_role: str,
        game_version: str,
        ability: dict[str, Any],
        slot_keys: list[str],
    ) -> bytes:
        """Рендерит PNG-карточку способности напрямую из словаря статистики."""
        active_key = short_slot_key(ability)
        kind = ABILITY_TYPE_NAMES.get(str(ability.get("type") or "").lower())
        slot_code = kind or active_key
        raw_name = str(ability.get("name") or "?")
        ability_name = raw_name.strip() or "?"
        ability_desc = str(ability.get("description") or "Описание пока не добавлено.")
        tiles = build_ability_stat_tiles(ability)
        return self.render_ability_card(
            agent_name=agent_name,
            agent_role=agent_role,
            game_version=game_version,
            slot_code=slot_code,
            active_key=active_key,
            slot_keys=slot_keys,
            ability_name=ability_name,
            ability_desc=ability_desc,
            stat_tiles=tiles,
        )