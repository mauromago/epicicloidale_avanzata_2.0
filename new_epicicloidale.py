#!/usr/bin/env python3
# Copyright (C) 2026 [Mauromago/EpicicloideAvanzata]
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
import math
import re
from fractions import Fraction
import inkex
from inkex import Group, PathElement, TextElement, Tspan, paths

LOG_FILE = "/tmp/epicicloide_stats.log"


class EpicicloideAvanzataV2(inkex.EffectExtension):

    def add_arguments(self, pars):
        pars.add_argument("--active-tab", type=str, default="geometry_tab")
        pars.add_argument("--base_type", type=str, default="circle")
        pars.add_argument("--base_a", type=float, default=100.0)
        pars.add_argument("--base_b", type=float, default=50.0)
        pars.add_argument("--base_custom_x", type=str, default="100 * math.cos(t)")
        pars.add_argument("--base_custom_y", type=str, default="-50 * math.sin(t)")
        pars.add_argument("--roulette_type", type=str, default="circle")
        pars.add_argument("--roulette_a", type=float, default=30.0)
        pars.add_argument("--roulette_b", type=float, default=15.0)
        pars.add_argument("--roulette_custom_x", type=str, default="30 * math.cos(t)")
        pars.add_argument("--roulette_custom_y", type=str, default="15 * math.sin(t)")
        pars.add_argument("--dist_d", type=float, default=30.0)
        pars.add_argument("--phase_deg", type=float, default=0.0)
        pars.add_argument("--draw_base", type=inkex.Boolean, default=False)
        pars.add_argument("--only_base_preview", type=inkex.Boolean, default=False)
        pars.add_argument("--multiply_2pi", type=inkex.Boolean, default=True)
        pars.add_argument("--center_mode", type=str, default="page")
        pars.add_argument("--center_x", type=float, default=105.0)
        pars.add_argument("--center_y", type=float, default=148.5)
        pars.add_argument("--offset_x", type=float, default=0.0)
        pars.add_argument("--offset_y", type=float, default=0.0)
        pars.add_argument("--samples_per_rev", type=int, default=500)
        pars.add_argument("--num_revolutions", type=float, default=1.0)
        pars.add_argument("--auto_close", type=inkex.Boolean, default=False)
        pars.add_argument("--limit_mode", type=str, default="degrees")
        pars.add_argument("--limit_value", type=float, default=360)
        pars.add_argument("--draw_debug", type=inkex.Boolean, default=False)
        pars.add_argument("--placement", type=str, default="outside")
        pars.add_argument("--memo_command", type=str, default="")
        pars.add_argument("--stroke_width", type=float, default=0.10)
        pars.add_argument("--stroke_color", type=inkex.Color, default=inkex.Color(-16777216))

    def eval_expr(self, expr, t_val):
        if self.options.multiply_2pi:
            t_val = t_val * 2.0 * math.pi

        sanitized_expr = re.sub(r'(\d+(\.\d+)?)\s*([a-zA-Z\(])', r'\1*\3', expr)

        allowed_globals = {
            "__builtins__": {},
            "math": math,
            "t": t_val,
            "pi": math.pi,
            "abs": abs,
            "sin": math.sin,
            "cos": math.cos,
            "tan": math.tan,
            "sqrt": math.sqrt,
            "exp": math.exp,
            "log": math.log,
        }
        try:
            return float(eval(sanitized_expr, allowed_globals))
        except Exception as e:
            raise ValueError(f"Errore nella formula '{expr}' con t={t_val}: {e}")

    @staticmethod
    def _cubic_pos(p0, p1, p2, p3, u):
        mt = 1.0 - u
        mt2 = mt * mt
        u2 = u * u
        b0 = mt2 * mt
        b1 = 3.0 * mt2 * u
        b2 = 3.0 * mt * u2
        b3 = u2 * u
        x = b0 * p0[0] + b1 * p1[0] + b2 * p2[0] + b3 * p3[0]
        y = b0 * p0[1] + b1 * p1[1] + b2 * p2[1] + b3 * p3[1]
        return x, y

    @staticmethod
    def _cubic_der(p0, p1, p2, p3, u):
        mt = 1.0 - u
        c0 = 3.0 * mt * mt
        c1 = 6.0 * mt * u
        c2 = 3.0 * u * u
        dx = (
            c0 * (p1[0] - p0[0])
            + c1 * (p2[0] - p1[0])
            + c2 * (p3[0] - p2[0])
        )
        dy = (
            c0 * (p1[1] - p0[1])
            + c1 * (p2[1] - p1[1])
            + c2 * (p3[1] - p2[1])
        )
        return dx, dy

    @classmethod
    def _cubic_arc_length(cls, p0, p1, p2, p3, n_quad=32):
        total = 0.0
        for k in range(n_quad):
            u = (k + 0.5) / n_quad
            dx, dy = cls._cubic_der(p0, p1, p2, p3, u)
            total += math.hypot(dx, dy)
        return total / n_quad

    @staticmethod
    def _is_path_closed(path_obj, csp_subpath):
        has_zone_close = any(isinstance(seg, paths.ZoneClose) for seg in path_obj)
        start_pt = csp_subpath[0][1]
        end_pt = csp_subpath[-1][1]
        endpoints_coincident = math.hypot(start_pt[0] - end_pt[0], start_pt[1] - end_pt[1]) <= 1e-3
        return has_zone_close or endpoints_coincident

    @staticmethod
    def _reverse_cubic_subpath(csp_subpath):
        rev = []
        for node in reversed(csp_subpath):
            rev.append([
                [node[2][0], node[2][1]],
                [node[1][0], node[1][1]],
                [node[0][0], node[0][1]],
            ])
        return rev

    def _build_segments_from_subpath(self, csp_subpath, close_gap=True):
        segments = []
        for i in range(len(csp_subpath) - 1):
            p0 = tuple(csp_subpath[i][1])
            p1 = tuple(csp_subpath[i][2])
            p2 = tuple(csp_subpath[i + 1][0])
            p3 = tuple(csp_subpath[i + 1][1])
            length = self._cubic_arc_length(p0, p1, p2, p3, n_quad=32)
            if length > 1e-7:
                segments.append((p0, p1, p2, p3, length))

        if close_gap and csp_subpath:
            start_pt = tuple(csp_subpath[0][1])
            end_pt = tuple(csp_subpath[-1][1])
            gap = math.hypot(start_pt[0] - end_pt[0], start_pt[1] - end_pt[1])
            if gap > 1e-5:
                segments.append((end_pt, end_pt, start_pt, start_pt, gap))

        return segments

    def _compute_signed_area_svg(self, segments, n_pts=256):
        pts = []
        for p0, p1, p2, p3, _ in segments:
            for k in range(n_pts):
                pts.append(self._cubic_pos(p0, p1, p2, p3, k / n_pts))
        if len(pts) < 3:
            return 0.0
        area2 = 0.0
        for i in range(len(pts)):
            x0, y0 = pts[i]
            x1, y1 = pts[(i + 1) % len(pts)]
            area2 += x0 * y1 - x1 * y0
        return 0.5 * area2

    def _find_right_centroid_start(self, segments):
        sample_pts = []
        for p0, p1, p2, p3, _ in segments:
            for k in range(32):
                sample_pts.append(self._cubic_pos(p0, p1, p2, p3, k / 32.0))

        cx = sum(p[0] for p in sample_pts) / len(sample_pts)
        cy = sum(p[1] for p in sample_pts) / len(sample_pts)

        best_s = None
        best_x = -float("inf")
        cum_s = 0.0

        for p0, p1, p2, p3, seg_len in segments:
            n_sub = 200
            prev_x, prev_y = self._cubic_pos(p0, p1, p2, p3, 0.0)
            for k in range(1, n_sub + 1):
                u = k / n_sub
                curr_x, curr_y = self._cubic_pos(p0, p1, p2, p3, u)
                dy = curr_y - prev_y
                if abs(dy) > 1e-12 and ((prev_y <= cy <= curr_y) or (curr_y <= cy <= prev_y)):
                    alpha = (cy - prev_y) / dy
                    alpha = max(0.0, min(1.0, alpha))
                    ix = prev_x + alpha * (curr_x - prev_x)
                    if ix >= cx and ix > best_x:
                        best_x = ix
                        best_s = cum_s + ((k - 1 + alpha) / n_sub) * seg_len
                prev_x, prev_y = curr_x, curr_y
            cum_s += seg_len

        if best_s is None:
            cum_s = 0.0
            for p0, p1, p2, p3, seg_len in segments:
                for k in range(101):
                    u = k / 100.0
                    x, _ = self._cubic_pos(p0, p1, p2, p3, u)
                    if x > best_x:
                        best_x = x
                        best_s = cum_s + u * seg_len
                cum_s += seg_len

        return best_s if best_s is not None else 0.0, cx, cy

    def _get_selected_path_center(self):
        selected_elems = list(self.svg.selection.values())
        if not selected_elems:
            return None
        elem = selected_elems[0]
        if not isinstance(elem, PathElement):
            return None
        path_obj = elem.path.to_absolute()
        xfm = elem.composed_transform()
        if xfm:
            path_obj = path_obj.transform(xfm)
        csp = paths.CubicSuperPath(path_obj)
        if not csp or len(csp[0]) < 2:
            return None
        segments = self._build_segments_from_subpath(csp[0], close_gap=True)
        if not segments:
            return None
        _, cx, cy = self._find_right_centroid_start(segments)
        return cx, cy

    def prepare_selected_base(self):
        selected_elems = list(self.svg.selection.values())
        if len(selected_elems) != 1:
            inkex.errormsg("Seleziona un solo oggetto sul disegno per usarlo come curva di base.")
            return False

        elem = selected_elems[0]
        if not isinstance(elem, PathElement):
            inkex.errormsg("L'oggetto selezionato non è un tracciato. Convertilo in tracciato prima di procedere.")
            return False

        path_obj = elem.path.to_absolute()
        xfm = elem.composed_transform()
        if xfm:
            path_obj = path_obj.transform(xfm)

        csp = paths.CubicSuperPath(path_obj)
        if not csp or len(csp[0]) < 2:
            inkex.errormsg("Il tracciato selezionato non contiene segmenti validi.")
            return False

        if not self._is_path_closed(path_obj, csp[0]):
            inkex.errormsg("Il tracciato selezionato deve essere chiuso per essere usato come curva di base.")
            return False

        subpath = csp[0]
        segments = self._build_segments_from_subpath(subpath, close_gap=True)
        if not segments:
            inkex.errormsg("Lunghezza del tracciato selezionato nulla.")
            return False

        signed_area_svg = self._compute_signed_area_svg(segments)
        if signed_area_svg > 0.0:
            subpath = self._reverse_cubic_subpath(subpath)
            segments = self._build_segments_from_subpath(subpath, close_gap=True)

        start_s, center_x, center_y = self._find_right_centroid_start(segments)

        self.sel_segments = segments
        self.sel_start_s = start_s
        self.sel_orig_center = (center_x, center_y)
        self.sel_total_len = sum(seg[4] for seg in segments)

        self.sel_cum_s = [0.0]
        acc = 0.0
        for _, _, _, _, seg_len in segments:
            acc += seg_len
            self.sel_cum_s.append(acc)

        return True

    def _eval_selected_at_arc_s(self, arc_s):
        s_wrapped = (self.sel_start_s + arc_s) % self.sel_total_len

        low, high = 0, len(self.sel_segments) - 1
        while low < high:
            mid = (low + high + 1) // 2
            if self.sel_cum_s[mid] <= s_wrapped:
                low = mid
            else:
                high = mid - 1

        p0, p1, p2, p3, seg_len = self.sel_segments[low]
        local_s = s_wrapped - self.sel_cum_s[low]
        u = local_s / seg_len if seg_len > 0 else 0.0
        u = max(0.0, min(1.0, u))

        x, y = self._cubic_pos(p0, p1, p2, p3, u)
        dx_u, dy_u = self._cubic_der(p0, p1, p2, p3, u)
        speed = math.hypot(dx_u, dy_u)
        if speed > 1e-9:
            tx, ty = dx_u / speed, dy_u / speed
        else:
            tx, ty = 1.0, 0.0

        cx, cy = self.sel_orig_center
        return x - cx, y - cy, tx, ty

    def _phase_to_param_offset(self):
        frac = self.options.phase_deg / 360.0
        if self.options.base_type == "selected":
            return frac
        return frac if self.options.multiply_2pi else (frac * 2.0 * math.pi)

    def _resolve_revs_limit(self, q_giri_chiusura):
        if self.options.auto_close:
            return float(q_giri_chiusura)
        # --- DEBUG LIMITE ANGOLARE / FRAZIONE ---
        # Decommenta le 4 righe qui sotto per limitare la curva tramite limit_mode / limit_value (es. ANGOLO in gradi)
        #mode = self.options.limit_mode
        #val = float(self.options.limit_value)
        #if mode == "fraction" or mode == "degrees":
        #    return val / 360.0 if mode == "degrees" else val
        return float(self.options.num_revolutions)

    def base_pos(self, a):
        if self.options.base_type == "selected":
            x, y, _, _ = self._eval_selected_at_arc_s(a * self.sel_total_len)
            return x, y
        elif self.options.base_type == "circle":
            R = self.options.base_a
            angle = a * (2 * math.pi if self.options.multiply_2pi else 1.0)
            return R * math.cos(angle), -R * math.sin(angle)
        elif self.options.base_type == "ellipse":
            angle = a * (2 * math.pi if self.options.multiply_2pi else 1.0)
            return self.options.base_a * math.cos(angle), -self.options.base_b * math.sin(angle)
        else:
            return (
                self.eval_expr(self.options.base_custom_x, a),
                self.eval_expr(self.options.base_custom_y, a),
            )

    def base_der(self, a):
        if self.options.base_type == "selected":
            _, _, tx, ty = self._eval_selected_at_arc_s(a * self.sel_total_len)
            return tx * self.sel_total_len, ty * self.sel_total_len

        h = 1e-6
        xp, yp = self.base_pos(a + h)
        xm, ym = self.base_pos(a - h)
        return (xp - xm) / (2 * h), (yp - ym) / (2 * h)

    def base_ds(self, a):
        if self.options.base_type == "selected":
            return self.sel_total_len
        dx, dy = self.base_der(a)
        return math.hypot(dx, dy)

    def roulette_pos(self, b):
        if self.options.roulette_type == "circle":
            R = self.options.roulette_a
            angle = b * (2 * math.pi if self.options.multiply_2pi else 1.0)
            return R * math.cos(angle), R * math.sin(angle)
        elif self.options.roulette_type == "ellipse":
            angle = b * (2 * math.pi if self.options.multiply_2pi else 1.0)
            return self.options.roulette_a * math.cos(angle), self.options.roulette_b * math.sin(angle)
        else:
            return (
                self.eval_expr(self.options.roulette_custom_x, b),
                self.eval_expr(self.options.roulette_custom_y, b),
            )

    def roulette_der(self, b):
        h = 1e-6
        xp, yp = self.roulette_pos(b + h)
        xm, ym = self.roulette_pos(b - h)
        return (xp - xm) / (2 * h), (yp - ym) / (2 * h)

    def roulette_ds(self, b):
        dx, dy = self.roulette_der(b)
        return math.hypot(dx, dy)

    def compute_single_loop_lengths(self):
        steps = 2000
        dt = (1.0 if self.options.multiply_2pi else (2 * math.pi)) / steps

        if self.options.base_type == "selected":
            len_base = self.sel_total_len
        else:
            len_base = sum(self.base_ds((i + 0.5) * dt) * dt for i in range(steps))

        len_roulette = sum(self.roulette_ds((i + 0.5) * dt) * dt for i in range(steps))
        return len_base, len_roulette

    def write_log(self, len_base, len_roulette, ratio, q_giri, p_rotazioni, num_revs):
        try:
            with open(LOG_FILE, "w") as f:
                f.write("=== STATISTICHE EPICICLOIDE (IN REAL-TIME) ===\n")
                f.write(f"Perimetro Base (1 giro)    : {len_base:10.2f} mm\n")
                f.write(f"Perimetro Rulletta (1 giro): {len_roulette:10.2f} mm\n")
                f.write(f"Rapporto Perimetri (B/R)   : {ratio:10.4f}\n")
                f.write(f"Fase Iniziale              : {self.options.phase_deg:10.1f} deg\n")
                f.write("-" * 46 + "\n")
                f.write(f"Giri sulla Base x Chiusura : {q_giri}\n")
                f.write(f"Rotazioni Rulletta Totali  : {p_rotazioni}\n")
                f.write(f"Giri Generati Attuali      : {num_revs:.2f}\n")
                f.write("-" * 46 + "\n")

                if self.options.roulette_type == "circle" and self.options.base_type == "circle":
                    r_base = self.options.base_a
                    ideal_r3 = r_base / 3.0
                    ideal_r4 = r_base / 4.0
                    f.write("[INFO RAGGI CIRCOLARI]\n")
                    f.write(f" Per 3 lobi (q=1, p=3) -> Rulletta = {ideal_r3:.2f} mm\n")
                    f.write(f" Per 4 lobi (q=1, p=4) -> Rulletta = {ideal_r4:.2f} mm\n")

                if q_giri > 50:
                    f.write("\n[ATTENZIONE] Curva quasi-infinita o irrazionale!\n")
                    f.write("Aumenta/diminuisci la rulletta per semplificare la chiusura.\n")
                elif num_revs < q_giri:
                    f.write(f"\n[SUGGERIMENTO] Mancano {q_giri - num_revs:.2f} giri per chiudere la curva.\n")
                elif num_revs == q_giri:
                    f.write("\n[OK] La curva si chiuderà perfettamente!\n")
        except Exception:
            pass

    def precalculate_arcs(self, total_samples, max_a, phase_offset, len_roulette_1=None):
        dt_a = max_a / total_samples
        s_base_table = [0.0]
        curr_s = 0.0
        for i in range(total_samples):
            a_mid = phase_offset + (i + 0.5) * dt_a
            curr_s += self.base_ds(a_mid) * dt_a
            s_base_table.append(curr_s)

        if self.options.roulette_type == "circle":
            return s_base_table, None, None

        one_rev_b = 1.0 if self.options.multiply_2pi else (2.0 * math.pi)
        if len_roulette_1 and len_roulette_1 > 1e-9:
            max_b = ((curr_s / len_roulette_1) + 2.0) * one_rev_b
        else:
            r_ref = self.options.roulette_a if self.options.roulette_a > 0 else 1.0
            max_b = (curr_s / r_ref) + 10.0

        b_samples = max(int(total_samples * 1.5), 1000)
        dt_b = max_b / b_samples

        b_grid = []
        s_roulette_table = []
        curr_sb = 0.0

        for i in range(b_samples + 1):
            b_val = i * dt_b
            b_grid.append(b_val)
            if i == 0:
                s_roulette_table.append(0.0)
            else:
                b_mid = (i - 0.5) * dt_b
                curr_sb += self.roulette_ds(b_mid) * dt_b
                s_roulette_table.append(curr_sb)

        return s_base_table, b_grid, s_roulette_table

    def lookup_b_for_s(self, target_s, b_grid, s_roulette_table):
        if self.options.roulette_type == "circle":
            R = self.options.roulette_a
            val = target_s / R
            if self.options.multiply_2pi:
                val = val / (2.0 * math.pi)
            return val

        low, high = 0, len(s_roulette_table) - 1
        while high - low > 1:
            mid = (low + high) // 2
            if s_roulette_table[mid] <= target_s:
                low = mid
            else:
                high = mid

        s0, s1 = s_roulette_table[low], s_roulette_table[high]
        b0, b1 = b_grid[low], b_grid[high]

        if s1 == s0:
            return b0

        t = (target_s - s0) / (s1 - s0)
        return b0 + t * (b1 - b0)

    def points_to_bezier_path(self, points):
        n = len(points)
        if n < 2:
            return ""
        if n == 2:
            return f"M {points[0][0]:.3f},{points[0][1]:.3f} L {points[1][0]:.3f},{points[1][1]:.3f}"

        tangents = []
        for i in range(n):
            if i == 0:
                tx, ty = points[1][0] - points[0][0], points[1][1] - points[0][1]
            elif i == n - 1:
                tx, ty = points[n - 1][0] - points[n - 2][0], points[n - 1][1] - points[n - 2][1]
            else:
                tx = (points[i + 1][0] - points[i - 1][0]) / 2.0
                ty = (points[i + 1][1] - points[i - 1][1]) / 2.0
            tangents.append((tx, ty))

        path_cmds = [f"M {points[0][0]:.3f},{points[0][1]:.3f}"]
        for i in range(n - 1):
            p0x, p0y = points[i]
            p1x, p1y = points[i + 1]
            t0x, t0y = tangents[i]
            t1x, t1y = tangents[i + 1]

            cp1x, cp1y = p0x + t0x / 3.0, p0y + t0y / 3.0
            cp2x, cp2y = p1x - t1x / 3.0, p1y - t1y / 3.0
            path_cmds.append(f"C {cp1x:.3f},{cp1y:.3f} {cp2x:.3f},{cp2y:.3f} {p1x:.3f},{p1y:.3f}")

        return " ".join(path_cmds)

    def build_stroke_style(self, width_mm):
        color = self.options.stroke_color
        if color is None:
            hex_col = "#000000"
            opacity = 1.0
        else:
            rgb = color.to_rgb()
            hex_col = f"#{rgb.red:02x}{rgb.green:02x}{rgb.blue:02x}"
            opacity = color.alpha if color.alpha is not None else 1.0
        return f"stroke:{hex_col};stroke-opacity:{opacity:.4f};stroke-width:{width_mm:.3f};fill:none"

    def _resolve_center(self):
        mode = self.options.center_mode
        if mode == "base":
            if self.options.base_type == "selected" and hasattr(self, "sel_orig_center"):
                return self.sel_orig_center[0], self.sel_orig_center[1]
            sel_center = self._get_selected_path_center()
            if sel_center is not None:
                return sel_center
            viewbox = self.svg.get_viewbox()
            return viewbox[0] + viewbox[2] / 2.0, viewbox[1] + viewbox[3] / 2.0
        if mode == "coords":
            return float(self.options.center_x), float(self.options.center_y)
        viewbox = self.svg.get_viewbox()
        return viewbox[0] + viewbox[2] / 2.0, viewbox[1] + viewbox[3] / 2.0

    @staticmethod
    def _add_label(parent, x, y, text, color):
        lbl = TextElement()
        lbl.set("x", f"{x:.3f}")
        lbl.set("y", f"{y:.3f}")
        lbl.set("style", f"font-size:3.5px;font-family:sans-serif;fill:{color};stroke:none")
        tspan = Tspan()
        tspan.text = text
        lbl.append(tspan)
        parent.append(lbl)

    def _build_debug_overlay(self, cx, cy, state):
        grp = Group()
        grp.set("inkscape:label", "cycloid_debug")

        x1, y1 = cx + state["x1"], cy + state["y1"]
        c_x, c_y = cx + state["center_x"], cy + state["center_y"]
        p_x, p_y = cx + state["px"], cy + state["py"]
        theta = state["theta"]
        cos_t, sin_t = math.cos(theta), math.sin(theta)
        r = float(self.options.roulette_a)

        # Sagoma reale della rulletta ruotata di theta nel punto finale
        roul_pts = []
        n_c = 64
        one_rev_b = 1.0 if self.options.multiply_2pi else (2.0 * math.pi)
        for k in range(n_c + 1):
            b_k = (k / n_c) * one_rev_b
            rx, ry = self.roulette_pos(b_k)
            wx = c_x + (rx * cos_t - ry * sin_t)
            wy = c_y + (rx * sin_t + ry * cos_t)
            roul_pts.append((wx, wy))
        roulette_el = PathElement()
        roulette_el.set("d", self.points_to_bezier_path(roul_pts) + " Z")
        roulette_el.set("style", "stroke:#0077cc;stroke-width:0.25;stroke-dasharray:1.5,1;fill:none")
        grp.append(roulette_el)

        # Marcatori punto di contatto e centro rulletta
        arm = 2.5
        for pt, col, name in (
            ((x1, y1), "#cc0000", "contact"),
            ((c_x, c_y), "#0077cc", "center"),
        ):
            cross = PathElement()
            cross.set(
                "d",
                f"M {pt[0]-arm:.3f},{pt[1]:.3f} L {pt[0]+arm:.3f},{pt[1]:.3f} "
                f"M {pt[0]:.3f},{pt[1]-arm:.3f} L {pt[0]:.3f},{pt[1]+arm:.3f}",
            )
            cross.set("style", f"stroke:{col};stroke-width:0.35;fill:none")
            grp.append(cross)
            self._add_label(grp, pt[0] + 1.5, pt[1] - 1.5, name, col)

        # Vettori: T (tangente), N (normale), R_vec (centro-contatto), pen (centro-penna)
        vec_scale = max(12.0, r * 0.6)
        vectors = [
            ((x1, y1), (x1 + state["tx"] * vec_scale, y1 + state["ty"] * vec_scale), "#008800", "T"),
            ((x1, y1), (x1 + state["normal_x"] * vec_scale, y1 + state["normal_y"] * vec_scale), "#cc6600", "N"),
            ((c_x, c_y), (x1, y1), "#990099", "R_vec"),
            ((c_x, c_y), (p_x, p_y), "#222222", "pen"),
        ]
        for p_start, p_end, col, name in vectors:
            seg = PathElement()
            seg.set("d", f"M {p_start[0]:.3f},{p_start[1]:.3f} L {p_end[0]:.3f},{p_end[1]:.3f}")
            seg.set("style", f"stroke:{col};stroke-width:0.35;fill:none")
            grp.append(seg)
            self._add_label(grp, p_end[0] + 1.5, p_end[1] + 1.5, name, col)

        return grp

    def generate_single_curve(self, cx, cy, total_samples, max_a, phase_offset, stroke_style, len_roulette_1=None):
        s_base_table, b_grid, s_roulette_table = self.precalculate_arcs(
            total_samples, max_a, phase_offset, len_roulette_1=len_roulette_1
        )
        points_cycloid = []

        is_outside = self.options.placement == "outside"
        is_circle_roulette = self.options.roulette_type == "circle"
        r_effective = self.options.roulette_a
        sign = 1.0 if is_outside else -1.0
        phase_rad = math.radians(self.options.phase_deg)
        last_state = None

        if not is_circle_roulette and not is_outside:
            inkex.errormsg(
                "Nota: la modalità interna (ipocicloide) con rulletta ellittica o custom è attualmente "
                "in fase di revisione e non ancora supportata correttamente."
            )

        for i in range(total_samples + 1):
            a = phase_offset + (i / total_samples) * max_a
            x1, y1 = self.base_pos(a)
            dx1, dy1 = self.base_der(a)
            length = math.hypot(dx1, dy1) or 1e-6

            tx, ty = dx1 / length, dy1 / length
            nx, ny = -ty, tx
            normal_x, normal_y = sign * nx, sign * ny

            s_target = s_base_table[i]

            if is_circle_roulette:
                # 1. Ramo rulletta circolare (epicicloide e ipocicloide validati)
                center_x = x1 + normal_x * r_effective
                center_y = y1 + normal_y * r_effective

                contact_angle = math.atan2(y1 - center_y, x1 - center_x)
                roll = (s_target / r_effective) if r_effective else 0.0

                if is_outside:
                    theta = contact_angle - (roll + phase_rad)
                else:
                    theta = contact_angle + (roll + phase_rad)
            elif is_outside:
                # 2. Ramo rulletta ellittica o parametrica — ESTERNO (epicicloide)
                # Ripristina la logica delle tangenti già funzionante sulle curve esterne
                b = self.lookup_b_for_s(s_target, b_grid, s_roulette_table)
                ru, rv = self.roulette_pos(b)
                du, dv = self.roulette_der(b)
                alpha_base = math.atan2(dy1, dx1)
                alpha_roulette = math.atan2(dv, du)

                theta = alpha_base - alpha_roulette - phase_rad

                cos_t, sin_t = math.cos(theta), math.sin(theta)
                center_x = x1 - (ru * cos_t - rv * sin_t)
                center_y = y1 - (ru * sin_t + rv * cos_t)
            else:
                # 3. Ramo rulletta ellittica o parametrica — INTERNO (ipocicloide)
                # Segnaposto isolato in attesa della revisione matematica dedicata
                b = self.lookup_b_for_s(s_target, b_grid, s_roulette_table)
                ru, rv = self.roulette_pos(b)
                du, dv = self.roulette_der(b)
                alpha_base = math.atan2(dy1, dx1)
                alpha_roulette = math.atan2(dv, du)

                theta = alpha_base + alpha_roulette + phase_rad

                cos_t, sin_t = math.cos(theta), math.sin(theta)
                center_x = x1 - (ru * cos_t - rv * sin_t)
                center_y = y1 - (ru * sin_t + rv * cos_t)

            d_local_x = self.options.dist_d
            d_local_y = 0.0

            cos_t, sin_t = math.cos(theta), math.sin(theta)

            px = center_x + (d_local_x * cos_t - d_local_y * sin_t)
            py = center_y + (d_local_x * sin_t + d_local_y * cos_t)

            points_cycloid.append((cx + px, cy + py))
            last_state = {
                "x1": x1, "y1": y1,
                "tx": tx, "ty": ty,
                "normal_x": normal_x, "normal_y": normal_y,
                "center_x": center_x, "center_y": center_y,
                "px": px, "py": py,
                "theta": theta,
            }

        self._last_debug_state = last_state

        cycloid_path_str = self.points_to_bezier_path(points_cycloid)
        if self.options.auto_close and cycloid_path_str and not cycloid_path_str.endswith("Z"):
            cycloid_path_str = f"{cycloid_path_str} Z"

        cycloid_element = PathElement()
        cycloid_element.set("d", cycloid_path_str)
        cycloid_element.set("style", stroke_style)
        return cycloid_element

    def effect(self):
        if self.options.base_type == "selected":
            if not self.prepare_selected_base():
                return

        len_base_1, len_roulette_1 = self.compute_single_loop_lengths()
        ratio = len_base_1 / len_roulette_1 if len_roulette_1 > 0 else 1.0

        frac = Fraction(ratio).limit_denominator(100)
        q_giri_chiusura = frac.denominator
        p_rotazioni_rulletta = frac.numerator

        num_revs = self._resolve_revs_limit(q_giri_chiusura)

        self.write_log(
            len_base_1, len_roulette_1, ratio, q_giri_chiusura, p_rotazioni_rulletta, num_revs
        )

        cx, cy = self._resolve_center()

        total_samples = max(1, int(self.options.samples_per_rev * num_revs))
        if self.options.base_type == "selected":
            max_a = num_revs
        else:
            max_a = num_revs if self.options.multiply_2pi else (2 * math.pi * num_revs)

        phase_offset = self._phase_to_param_offset()
        layer = self.svg.get_current_layer()

        points_base = []
        if self.options.only_base_preview or self.options.draw_base:
            base_samples = self.options.samples_per_rev
            one_rev_a = 1.0 if (self.options.base_type == "selected" or self.options.multiply_2pi) else (2 * math.pi)
            for i in range(base_samples + 1):
                a = (i / base_samples) * one_rev_a
                bx, by = self.base_pos(a)
                points_base.append((cx + bx, cy + by))

        if self.options.only_base_preview:
            base_path_str = self.points_to_bezier_path(points_base)
            base_element = PathElement()
            base_element.set("d", base_path_str)
            base_element.set("style", "stroke:#880000;stroke-width:0.1;fill:none")
            layer.append(base_element)
            return

        if self.options.draw_base and points_base:
            base_path_str = self.points_to_bezier_path(points_base)
            base_element = PathElement()
            base_element.set("d", base_path_str)
            base_element.set("style", "stroke:#880000;stroke-width:0.1;fill:none")
            layer.append(base_element)

        stroke_style = self.build_stroke_style(self.options.stroke_width)
        cycloid_element = self.generate_single_curve(
            cx, cy, total_samples, max_a, phase_offset, stroke_style, len_roulette_1=len_roulette_1
        )
        layer.append(cycloid_element)

        if self.options.draw_debug and getattr(self, "_last_debug_state", None):
            layer.append(self._build_debug_overlay(cx, cy, self._last_debug_state))


if __name__ == "__main__":
    EpicicloideAvanzataV2().run()
