from io import BytesIO
from typing import Any

import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from app.domain.models import AgentStatsDoc

BG_COLOR = "#0F1923"
PANEL_COLOR = "#162432"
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
    def _draw_jojo_radar(ax, radar: dict[str, int]) -> None:
        values = [int(radar.get(k, 1)) for k, _ in RADAR_KEYS]
        labels = [lbl for _, lbl in RADAR_KEYS]

        angles = np.linspace(0, 2 * np.pi, len(labels), endpoint=False).tolist()
        angles_closed = angles + angles[:1]
        vals_closed = values + values[:1]

        ax.set_facecolor(PANEL_COLOR)
        ax.set_theta_offset(np.pi / 2)
        ax.set_theta_direction(-1)
        ax.set_ylim(0, 6.2)

        ax.set_yticks([1, 2, 3, 4, 5, 6])
        ax.set_yticklabels([])
        ax.set_xticks(angles)
        ax.set_xticklabels([])
        ax.yaxis.grid(True, color="#2A3E52", linestyle="--", linewidth=0.8)
        ax.xaxis.grid(True, color="#334B63", linewidth=0.9)
        ax.spines["polar"].set_color(ACCENT_GOLD)
        ax.spines["polar"].set_linewidth(1.6)

        for r, letter in RANK_LABELS.items():
            ax.text(
                0.12,
                r - 0.15,
                letter,
                color=MUTED_COLOR,
                fontsize=8,
                fontweight="bold",
                ha="left",
                va="center",
            )

        ax.plot(angles_closed, vals_closed, color=ACCENT_RED, linewidth=2.6)
        ax.fill(angles_closed, vals_closed, color=ACCENT_RED, alpha=0.35)
        ax.scatter(angles, values, color=ACCENT_GOLD, edgecolor=BG_COLOR, s=50, zorder=5)

        for angle, label, val in zip(angles, labels, values):
            rank = RANK_LABELS.get(val, "?")
            deg = np.degrees(angle)
            if np.isclose(deg, 0):
                ha, va, r_pos = "center", "bottom", 6.8
            elif 0 < deg < 180:
                ha, va, r_pos = "left", "center", 6.9
            else:
                ha, va, r_pos = "right", "center", 6.9

            ax.text(
                angle,
                r_pos,
                f"{label}\n[{rank}]",
                color=TEXT_COLOR,
                fontsize=10,
                fontweight="bold",
                ha=ha,
                va=va,
                clip_on=False,
            )

    def render_agent_radar(
        self,
        agent_name: str,
        doc: AgentStatsDoc,
        buy_cost: int,
        avg_buy_cost: float | None,
    ) -> bytes:
        fig = Figure(figsize=(6.8, 6.5), dpi=140, facecolor=BG_COLOR)
        ax_radar = fig.add_subplot(111, projection="polar")
        self._draw_jojo_radar(ax_radar, doc.radar)

        title = f"{agent_name}" + (f" · {doc.role}" if doc.role else "")
        fig.suptitle(title, color=TEXT_COLOR, fontsize=15, fontweight="bold", y=0.96)

        footer_parts = [f"Закуп: {buy_cost} кр."]
        if avg_buy_cost is not None:
            footer_parts.append(f"Ср. по игре: {avg_buy_cost:.0f} кр.")
        if doc.release_patch:
            footer_parts.append(f"Патч: {doc.release_patch}")

        fig.text(
            0.5,
            0.03,
            "   |   ".join(footer_parts),
            ha="center",
            color=MUTED_COLOR,
            fontsize=9,
        )
        fig.subplots_adjust(left=0.20, right=0.80, top=0.81, bottom=0.13)
        return self._to_png(fig)

    def render_ability_timings(
        self,
        agent_name: str,
        ability: dict[str, Any],
    ) -> bytes | None:
        field_map = [
            ("windup", "Задержка", ACCENT_GOLD),
            ("max_cast_duration", "Макс. каст", ACCENT_GOLD),
            ("duration", "Длительность", ACCENT_CYAN),
            ("duration_PF", "Длит. (огонь)", ACCENT_CYAN),
            ("duration_AF", "Длит. (альт.)", "#38BDF8"),
            ("debuff", "Дебафф", ACCENT_PURPLE),
            ("cooldown", "Кулдаун", ACCENT_RED),
        ]
        metrics = [
            (label, float(val), color)
            for key, label, color in field_map
            if isinstance((val := ability.get(key)), (int, float)) and val > 0
        ]
        if not metrics:
            return None

        fig = Figure(figsize=(6.2, 3.4), dpi=130, facecolor=BG_COLOR)
        ax = fig.add_subplot(111)
        ax.set_facecolor(PANEL_COLOR)
        ax.tick_params(colors=TEXT_COLOR, labelsize=9)
        for spine in ax.spines.values():
            spine.set_color("#263849")

        names = [m[0] for m in metrics]
        vals = [m[1] for m in metrics]
        cols = [m[2] for m in metrics]
        bars = ax.barh(names, vals, color=cols, height=0.55)
        ax.invert_yaxis()
        ax.set_title("Временные параметры (сек.)", color=TEXT_COLOR, fontsize=10.5, fontweight="bold")
        max_v = max(vals)
        ax.set_xlim(0, max_v * 1.25)
        for bar, v in zip(bars, vals):
            ax.text(
                v + max_v * 0.03,
                bar.get_y() + bar.get_height() / 2,
                f"{v:g} с",
                va="center",
                color=TEXT_COLOR,
                fontsize=8.5,
            )

        extras = []
        if ability.get("damage_max"):
            extras.append(f"Макс. урон: {ability['damage_max']} HP")
        if ability.get("health"):
            extras.append(f"Прочность объекта: {ability['health']} HP")
        if extras:
            fig.text(0.5, 0.03, "   |   ".join(extras), ha="center", color=MUTED_COLOR, fontsize=9)

        key = ability.get("keybind") or "★"
        ab_name = str(ability.get("name", "?")).title()
        fig.suptitle(
            f"{agent_name} — [{key}] {ab_name}",
            color=TEXT_COLOR,
            fontsize=13,
            fontweight="bold",
            y=0.95,
        )
        fig.subplots_adjust(left=0.24, right=0.95, top=0.78, bottom=0.16)
        return self._to_png(fig)