#!/usr/bin/env python3
# -*- coding: utf-8 -*-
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
import inkex
from inkex import Group, PathElement, paths


class PathDoctor(inkex.EffectExtension):

    def add_arguments(self, pars):
        pars.add_argument("--active-tab", type=str, default="fix_tab")
        pars.add_argument("--auto_close", type=inkex.Boolean, default=True)
        pars.add_argument("--close_tolerance", type=float, default=1.0)
        pars.add_argument("--remove_duplicates", type=inkex.Boolean, default=True)
        pars.add_argument("--dup_tolerance", type=float, default=0.01)
        pars.add_argument("--inspect_nodes", type=inkex.Boolean, default=True)
        pars.add_argument("--angle_threshold_deg", type=float, default=25.0)
        pars.add_argument("--short_handle_thresh", type=float, default=0.05)
        pars.add_argument("--check_redundant", type=inkex.Boolean, default=True)
        pars.add_argument("--collinear_angle_deg", type=float, default=3.0)
        pars.add_argument("--short_seg_ratio", type=float, default=0.005)
        pars.add_argument("--check_curvature", type=inkex.Boolean, default=True)
        pars.add_argument("--marker_radius", type=float, default=2.0)
        pars.add_argument("--show_summary", type=inkex.Boolean, default=True)

    @staticmethod
    def _dist(p1, p2):
        return math.hypot(p1[0] - p2[0], p1[1] - p2[1])

    @staticmethod
    def _vec_angle(vx, vy):
        return math.atan2(vy, vx)

    @staticmethod
    def _angle_diff_deg(a1, a2):
        diff = abs(math.degrees(a1 - a2)) % 360.0
        if diff > 180.0:
            diff = 360.0 - diff
        return diff

    @staticmethod
    def _cubic_eval(p0, p1, p2, p3, t):
        mt = 1.0 - t
        mt2 = mt * mt
        t2 = t * t
        a = mt2 * mt
        b = 3.0 * mt2 * t
        c = 3.0 * mt * t2
        d = t2 * t

        x = a * p0[0] + b * p1[0] + c * p2[0] + d * p3[0]
        y = a * p0[1] + b * p1[1] + c * p2[1] + d * p3[1]

        dx = 3.0 * mt2 * (p1[0] - p0[0]) + 6.0 * mt * t * (p2[0] - p1[0]) + 3.0 * t2 * (p3[0] - p2[0])
        dy = 3.0 * mt2 * (p1[1] - p0[1]) + 6.0 * mt * t * (p2[1] - p1[1]) + 3.0 * t2 * (p3[1] - p2[1])

        ddx = 6.0 * mt * (p2[0] - 2.0 * p1[0] + p0[0]) + 6.0 * t * (p3[0] - 2.0 * p2[0] + p1[0])
        ddy = 6.0 * mt * (p2[1] - 2.0 * p1[1] + p0[1]) + 6.0 * t * (p3[1] - 2.0 * p2[1] + p1[1])

        return (x, y), (dx, dy), (ddx, ddy)

    @staticmethod
    def _signed_area(pts):
        if len(pts) < 3:
            return 0.0
        area2 = 0.0
        n = len(pts)
        for i in range(n):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % n]
            area2 += x1 * y2 - x2 * y1
        return 0.5 * area2

    def _min_curvature_radii(self, subpath, closed, steps_per_seg=40):
        n = len(subpath)
        if not closed or n < 2:
            return None

        segments = []
        samples = []
        for i in range(n):
            n0 = subpath[i]
            n1 = subpath[(i + 1) % n]
            p0, p1, p2, p3 = n0[1], n0[2], n1[0], n1[1]
            segments.append((p0, p1, p2, p3))
            for s in range(steps_per_seg):
                t = s / float(steps_per_seg)
                pt, _, _ = self._cubic_eval(p0, p1, p2, p3, t)
                samples.append(pt)

        area = self._signed_area(samples)
        if abs(area) < 1e-9:
            return None

        # Segno di curvatura corrispondente a concavità interna (= convessità esterna)
        in_concave_sign = -1.0 if area > 0.0 else 1.0

        min_r_in_conc = None
        min_pt_in_conc = None
        min_r_out_conc = None
        min_pt_out_conc = None

        for p0, p1, p2, p3 in segments:
            for s in range(steps_per_seg + 1):
                t = s / float(steps_per_seg)
                pt, d1, d2 = self._cubic_eval(p0, p1, p2, p3, t)
                speed = math.hypot(d1[0], d1[1])
                if speed < 1e-9:
                    continue
                cross = d1[0] * d2[1] - d1[1] * d2[0]
                signed_kappa = cross / (speed ** 3)
                proj = signed_kappa * in_concave_sign
                if abs(proj) <= 1e-9:
                    continue
                r = 1.0 / abs(signed_kappa)
                if proj > 0.0:
                    if min_r_in_conc is None or r < min_r_in_conc:
                        min_r_in_conc = r
                        min_pt_in_conc = pt
                else:
                    if min_r_out_conc is None or r < min_r_out_conc:
                        min_r_out_conc = r
                        min_pt_out_conc = pt

        return {
            "in_concave": (min_r_in_conc, min_pt_in_conc) if min_r_in_conc is not None else None,
            "out_concave": (min_r_out_conc, min_pt_out_conc) if min_r_out_conc is not None else None,
        }

    def _subpath_perimeter(self, subpath):
        total = 0.0
        for i in range(len(subpath) - 1):
            total += self._dist(subpath[i][1], subpath[i + 1][1])
        return total

    def _clean_duplicate_nodes(self, subpath, tol, is_closed=False):
        if len(subpath) <= 1:
            return subpath, 0

        cleaned = [subpath[0]]
        removed = 0
        for node in subpath[1:]:
            prev = cleaned[-1]
            if self._dist(prev[1], node[1]) <= tol:
                if self._dist(node[2], node[1]) > tol:
                    prev[2] = [node[2][0], node[2][1]]
                removed += 1
            else:
                cleaned.append(node)

        if not is_closed and len(cleaned) > 2 and self._dist(cleaned[-1][1], cleaned[0][1]) <= tol:
            if self._dist(cleaned[-1][0], cleaned[-1][1]) > tol:
                cleaned[0][0] = [cleaned[-1][0][0], cleaned[-1][0][1]]
            cleaned.pop()
            removed += 1

        return cleaned, removed

    @staticmethod
    def _merge_end_nodes(end_node, start_node):
        mx = 0.5 * (end_node[1][0] + start_node[1][0])
        my = 0.5 * (end_node[1][1] + start_node[1][1])
        dx = mx - end_node[1][0]
        dy = my - end_node[1][1]
        sx = mx - start_node[1][0]
        sy = my - start_node[1][1]

        merged_h_in = [end_node[0][0] + dx, end_node[0][1] + dy]
        merged_h_out = [start_node[2][0] + sx, start_node[2][1] + sy]
        return [merged_h_in, [mx, my], merged_h_out]

    def _stitch_open_subpaths(self, items, tol):
        joins_count = 0
        closed_count = 0

        for item in items:
            sub = item["nodes"]
            if not item["closed"] and len(sub) >= 2:
                if self._dist(sub[0][1], sub[-1][1]) <= tol:
                    if len(sub) > 2:
                        merged = self._merge_end_nodes(sub[-1], sub[0])
                        sub[0] = merged
                        sub.pop()
                    item["closed"] = True
                    closed_count += 1

        changed = True
        while changed:
            changed = False
            open_indices = [i for i, it in enumerate(items) if not it["closed"] and len(it["nodes"]) >= 2]
            best_pair = None
            best_dist = tol

            for i in open_indices:
                p_end_i = items[i]["nodes"][-1][1]
                for j in open_indices:
                    if i == j:
                        continue
                    p_start_j = items[j]["nodes"][0][1]
                    d = self._dist(p_end_i, p_start_j)
                    if d <= best_dist:
                        best_dist = d
                        best_pair = (i, j)

            if best_pair is not None:
                i, j = best_pair
                sub_a = items[i]["nodes"]
                sub_b = items[j]["nodes"]
                merged_node = self._merge_end_nodes(sub_a[-1], sub_b[0])
                combined = sub_a[:-1] + [merged_node] + sub_b[1:]

                is_ring = self._dist(combined[0][1], combined[-1][1]) <= tol
                if is_ring and len(combined) > 2:
                    ring_merged = self._merge_end_nodes(combined[-1], combined[0])
                    combined[0] = ring_merged
                    combined.pop()

                items[i] = {"nodes": combined, "closed": is_ring}
                items.pop(j)
                joins_count += 1
                if is_ring:
                    closed_count += 1
                changed = True

        return items, joins_count, closed_count

    def _inspect_subpath(self, subpath, closed):
        issues = []
        redundant_count = 0
        n = len(subpath)
        if n < 2:
            return issues, redundant_count

        perim = max(self._subpath_perimeter(subpath), 1e-9)
        min_seg_len = perim * self.options.short_seg_ratio

        if not closed:
            gap = self._dist(subpath[0][1], subpath[-1][1])
            if gap > 1e-6:
                issues.append({
                    "node_idx": 0,
                    "x": subpath[0][1][0],
                    "y": subpath[0][1][1],
                    "reasons": [f"estremo aperto (gap {gap:.3f})"],
                    "kind": "discontinuity",
                })
                issues.append({
                    "node_idx": n - 1,
                    "x": subpath[-1][1][0],
                    "y": subpath[-1][1][1],
                    "reasons": [f"estremo aperto (gap {gap:.3f})"],
                    "kind": "discontinuity",
                })

        for idx in range(n):
            if not closed and (idx == 0 or idx == n - 1):
                continue

            prev_idx = (idx - 1) % n
            next_idx = (idx + 1) % n

            prev_node = subpath[prev_idx]
            curr_node = subpath[idx]
            next_node = subpath[next_idx]

            p_prev = prev_node[1]
            h_prev_out = prev_node[2]
            h_in = curr_node[0]
            p_curr = curr_node[1]
            h_out = curr_node[2]
            h_next_in = next_node[0]
            p_next = next_node[1]

            len_in = self._dist(h_in, p_curr)
            len_out = self._dist(h_out, p_curr)
            d_prev = self._dist(p_prev, p_curr)
            d_next = self._dist(p_curr, p_next)

            reasons = []
            kinds = set()

            if len_in <= self.options.short_handle_thresh:
                reasons.append("maniglia entrante nulla/corta")
                kinds.add("discontinuity")
            if len_out <= self.options.short_handle_thresh:
                reasons.append("maniglia uscente nulla/corta")
                kinds.add("discontinuity")

            if len_in > 1e-9:
                tin_x = p_curr[0] - h_in[0]
                tin_y = p_curr[1] - h_in[1]
            elif self._dist(h_prev_out, p_prev) > 1e-9:
                tin_x = p_curr[0] - h_prev_out[0]
                tin_y = p_curr[1] - h_prev_out[1]
            else:
                tin_x = p_curr[0] - p_prev[0]
                tin_y = p_curr[1] - p_prev[1]

            if len_out > 1e-9:
                tout_x = h_out[0] - p_curr[0]
                tout_y = h_out[1] - p_curr[1]
            elif self._dist(h_next_in, p_next) > 1e-9:
                tout_x = p_next[0] - h_next_in[0]
                tout_y = p_next[1] - h_next_in[1]
            else:
                tout_x = p_next[0] - p_curr[0]
                tout_y = p_next[1] - p_curr[1]

            if math.hypot(tin_x, tin_y) > 1e-9 and math.hypot(tout_x, tout_y) > 1e-9:
                ang_in = self._vec_angle(tin_x, tin_y)
                ang_out = self._vec_angle(tout_x, tout_y)
                jump_deg = self._angle_diff_deg(ang_in, ang_out)
                if jump_deg >= self.options.angle_threshold_deg:
                    reasons.append(f"salto tangente {jump_deg:.1f}°")
                    kinds.add("discontinuity")

            if self.options.check_redundant and d_prev > 1e-9 and d_next > 1e-9:
                ang_chord_in = self._vec_angle(p_curr[0] - p_prev[0], p_curr[1] - p_prev[1])
                ang_chord_out = self._vec_angle(p_next[0] - p_curr[0], p_next[1] - p_curr[1])
                chord_turn_deg = self._angle_diff_deg(ang_chord_in, ang_chord_out)

                is_nearly_collinear = chord_turn_deg <= self.options.collinear_angle_deg
                is_short_step = (d_prev <= min_seg_len and d_next <= min_seg_len)

                if is_nearly_collinear and (len_in <= self.options.short_handle_thresh * 2.0 and len_out <= self.options.short_handle_thresh * 2.0):
                    reasons.append(f"nodo quasi collineare ({chord_turn_deg:.1f}°)")
                    kinds.add("redundant")
                    redundant_count += 1
                elif is_short_step and chord_turn_deg <= self.options.collinear_angle_deg * 2.0:
                    reasons.append("passo corto/ridondante")
                    kinds.add("redundant")
                    redundant_count += 1

            if reasons:
                issues.append({
                    "node_idx": idx,
                    "x": p_curr[0],
                    "y": p_curr[1],
                    "reasons": reasons,
                    "kind": "discontinuity" if "discontinuity" in kinds else "redundant",
                })

        return issues, redundant_count

    def _make_marker(self, idx, x, y, radius, kind, parent):
        g = Group()
        g.set("inkscape:label", f"Nodo_{idx}_{kind}")

        color = "#ff0044" if kind == "discontinuity" else "#ff9900"
        r = radius

        circle = inkex.Circle()
        circle.set("cx", f"{x:.3f}")
        circle.set("cy", f"{y:.3f}")
        circle.set("r", f"{r:.3f}")
        circle.set("style", f"fill:none;stroke:{color};stroke-width:0.35;stroke-opacity:0.95")
        g.append(circle)

        cross = PathElement()
        d = (
            f"M {x - r * 1.4:.3f},{y:.3f} L {x + r * 1.4:.3f},{y:.3f} "
            f"M {x:.3f},{y - r * 1.4:.3f} L {x:.3f},{y + r * 1.4:.3f}"
        )
        cross.set("d", d)
        cross.set("style", f"fill:none;stroke:{color};stroke-width:0.25;stroke-opacity:0.95")
        g.append(cross)

        parent.append(g)

    def effect(self):
        selected = [el for el in self.svg.selection.values() if isinstance(el, PathElement)]
        if not selected:
            inkex.errormsg("Seleziona almeno un tracciato.")
            return

        total_dups_removed = 0
        total_joins = 0
        total_closed = 0
        total_subpaths = 0
        total_redundant = 0
        all_issues = []
        curvature_notes = []

        for elem in selected:
            raw_path = elem.path.to_absolute()
            csp = paths.CubicSuperPath(raw_path)
            if not csp:
                continue

            subpath_has_z = [False] * len(csp)
            sub_idx = -1
            for seg in raw_path:
                if isinstance(seg, paths.Move):
                    sub_idx += 1
                elif isinstance(seg, paths.ZoneClose) and 0 <= sub_idx < len(subpath_has_z):
                    subpath_has_z[sub_idx] = True

            items = []
            for idx_s, subpath in enumerate(csp):
                total_subpaths += 1
                sub = [[list(pt) for pt in node] for node in subpath]

                if self.options.remove_duplicates:
                    sub, removed = self._clean_duplicate_nodes(
                        sub, self.options.dup_tolerance, is_closed=subpath_has_z[idx_s]
                    )
                    total_dups_removed += removed

                items.append({"nodes": sub, "closed": subpath_has_z[idx_s]})

            if self.options.auto_close:
                items, joins_cnt, closed_cnt = self._stitch_open_subpaths(
                    items, self.options.close_tolerance
                )
                total_joins += joins_cnt
                total_closed += closed_cnt

            new_csp = []
            for idx_s, it in enumerate(items):
                sub = it["nodes"]
                new_csp.append(sub)

                if self.options.check_curvature:
                    curv = self._min_curvature_radii(sub, it["closed"])
                    if curv is not None:
                        r_in, pt_in = curv["in_concave"] or (None, None)
                        r_out, pt_out = curv["out_concave"] or (None, None)
                        s_in = f"{r_in:.3f} @ ({pt_in[0]:.2f}, {pt_in[1]:.2f})" if r_in is not None else "n/d"
                        s_out = f"{r_out:.3f} @ ({pt_out[0]:.2f}, {pt_out[1]:.2f})" if r_out is not None else "n/d"
                        curvature_notes.append(
                            f"Sub {idx_s}: R_min concavo interno / convesso esterno = {s_in} | "
                            f"R_min convesso interno / concavo esterno = {s_out}"
                        )

                if self.options.inspect_nodes:
                    issues, red_cnt = self._inspect_subpath(sub, it["closed"])
                    total_redundant += red_cnt
                    for item in issues:
                        item["elem_id"] = elem.get("id") or "path"
                        item["subpath_idx"] = idx_s
                        all_issues.append(item)

            rebuilt = paths.CubicSuperPath(new_csp).to_path()
            final_path = paths.Path()
            cur_sub = -1
            sub_segments = []

            def flush_subpath(s_idx, segs):
                out = []
                if not segs:
                    return out
                out.extend(segs)
                should_close = items[s_idx]["closed"]
                if should_close and not any(isinstance(x, paths.ZoneClose) for x in segs):
                    out.append(paths.ZoneClose())
                return out

            for seg in rebuilt:
                if isinstance(seg, paths.Move):
                    if cur_sub >= 0:
                        final_path.extend(flush_subpath(cur_sub, sub_segments))
                    cur_sub += 1
                    sub_segments = [seg]
                else:
                    sub_segments.append(seg)
            if cur_sub >= 0:
                final_path.extend(flush_subpath(cur_sub, sub_segments))

            elem.path = final_path

        if self.options.inspect_nodes and all_issues:
            layer = self.svg.get_current_layer()
            marker_group = Group()
            marker_group.set("inkscape:label", "PathDoctor_NodiCritici")
            layer.append(marker_group)

            parent_xfm = (
                selected[0].getparent().composed_transform()
                if selected[0].getparent() is not None
                else None
            )
            if parent_xfm:
                marker_group.transform = parent_xfm

            for idx, issue in enumerate(all_issues, start=1):
                self._make_marker(
                    idx,
                    issue["x"],
                    issue["y"],
                    self.options.marker_radius,
                    issue["kind"],
                    marker_group,
                )

        if self.options.show_summary:
            lines = [
                f"Tracciati analizzati: {len(selected)} (sottotracciati iniziali: {total_subpaths}, finali: {len(new_csp)})",
                f"Nodi doppi rimossi: {total_dups_removed}",
                f"Giunzioni tra estremi eseguite: {total_joins}",
                f"Sottotracciati chiusi: {total_closed}",
                f"Segnalazioni totali: {len(all_issues)} (nodi ridondanti rilevati: {total_redundant})",
            ]
            if self.options.check_curvature and curvature_notes:
                lines.extend(curvature_notes)
            if self.options.check_redundant and total_redundant > 0:
                lines.append(
                    "Nota: rilevati nodi ridondanti/collineari. Valuta di usare prima la funzione "
                    "nativa 'Tracciato -> Semplifica' (Ctrl+L) prima di rilanciare l'analisi."
                )
            for idx, issue in enumerate(all_issues[:30], start=1):
                lines.append(
                    f"#{idx} [sub {issue['subpath_idx']}, nodo {issue['node_idx']} @ {issue['x']:.2f}, {issue['y']:.2f}]: "
                    + ", ".join(issue["reasons"])
                )
            if len(all_issues) > 30:
                lines.append(f"... e altre {len(all_issues) - 30} segnalazioni.")
            inkex.errormsg("\n".join(lines))


if __name__ == "__main__":
    PathDoctor().run()
