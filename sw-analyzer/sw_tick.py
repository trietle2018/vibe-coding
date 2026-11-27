#!/usr/bin/env python3
"""
SW Tick & Stats - tính chỉ số và tick cho monster Summoners War từ file SWEX (.json).

Cách dùng (Python 3.8+, không cần cài thêm thư viện):
    python sw_tick.py                       # hỏi tên monster, tự tìm file .json mới nhất cùng thư mục
    python sw_tick.py -n Okeanos            # xem mọi con Okeanos
    python sw_tick.py -n "Aragorn" -e water # lọc theo hệ
    python sw_tick.py -n Okeanos --lead 24  # cộng speed lead 24%
    python sw_tick.py --top 20              # 20 con nhanh nhất (RTA)
    python sw_tick.py -n Okeanos --mode normal --tower 15   # PvE thường, tower 15%
    python sw_tick.py -n Okeanos --buff     # tính thêm khi có speed buff
    python sw_tick.py -f "duong/dan/file.json" -n Okeanos
    python sw_tick.py --names               # tải tên + skill monster (cho sw_analyzer.html)

TỐI ƯU RUNE (--opt): mặc định giữ set + main slot 2/4/6 hiện tại, chỉ dùng rune trong kho
và rune đang mặc trên chính con đó, tối đa HP+DEF.
    python sw_tick.py -n Ereshion --opt --tick 29 --min acc=65 --max hp,def
    python sw_tick.py -n Aragorn -e water --opt --sets Violent --min spd=250 --max hp,def,res
    python sw_tick.py -n Okeanos -e fire --opt --max spd,hp --min cd=150,acc=45
    python sw_tick.py -n Ereshion --opt --tick 28 --use-all     # cho lấy rune từ monster khác
    Tùy chọn: --sets Violent,Will | any   --mains 2=spd,4=hp%,6=def% | any
              --min-level 12   --time 30 (giây)   --width 40 (số ứng viên mỗi slot)
    Chỉ số tối đa (--max) được cân bằng theo % so với hiện tại (RES/ACC/CR tính theo điểm, trần 100).

Chế độ (--mode): rta (mặc định, tick 1.5%, không tower), normal (7%), raid (4.5%).
Tên monster lấy từ SWARFARM (cần internet lần đầu), lưu cache vào sw_names_cache.json.
"""
import argparse, glob, json, math, os, sys, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "sw_names_cache.json")
API = "https://swarfarm.com/api/v2/monsters/"

ELEM = {1: "Water", 2: "Fire", 3: "Wind", 4: "Light", 5: "Dark"}
ELEM_IN = {"water": 1, "nuoc": 1, "fire": 2, "lua": 2, "wind": 3, "gio": 3,
           "light": 4, "sang": 4, "dark": 5, "toi": 5}
TICK = {"rta": 1.5, "normal": 7.0, "raid": 4.5}
SETS = {1: "Energy", 2: "Guard", 3: "Swift", 4: "Blade", 5: "Rage", 6: "Focus", 7: "Endure",
        8: "Fatal", 10: "Despair", 11: "Vampire", 13: "Violent", 14: "Nemesis", 15: "Will",
        16: "Shield", 17: "Revenge", 18: "Destroy", 19: "Fight", 20: "Determination",
        21: "Enhance", 22: "Accuracy", 23: "Tolerance", 24: "Seal", 25: "Intangible"}
FOUR_SETS = {3, 5, 8, 10, 11, 13}
# Rune stat ids: 1 HP, 2 HP%, 3 ATK, 4 ATK%, 5 DEF, 6 DEF%, 8 SPD, 9 CR, 10 CD, 11 RES, 12 ACC


# ---------------- tên monster (SWARFARM + cache) ----------------
def load_cache():
    try:
        with open(CACHE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_cache(c):
    try:
        with open(CACHE, "w", encoding="utf-8") as f:
            json.dump(c, f, ensure_ascii=False, indent=0)
    except OSError:
        pass


def api_get(params):
    url = API + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "sw-tick-script"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)


OFFLINE = [False]


def name_of(mid, cache):
    k = str(mid)
    if k in cache:
        return cache[k]
    if OFFLINE[0]:
        return f"#{mid}"
    try:
        res = api_get({"com2us_id": mid}).get("results", [])
        cache[k] = res[0]["name"] if res else f"#{mid}"
    except Exception:
        OFFLINE[0] = True  # mất mạng: không thử lại trong lần chạy này
        return f"#{mid}"  # offline: không lưu cache để lần sau thử lại
    return cache[k]


def fetch_all_names(cache):
    """Tải toàn bộ danh sách monster từ SWARFARM (theo trang) vào cache."""
    url = API + "?page=1"
    n = 0
    while url:
        req = urllib.request.Request(url, headers={"User-Agent": "sw-tick-script"})
        with urllib.request.urlopen(req, timeout=30) as r:
            page = json.load(r)
        for m in page.get("results", []):
            cache[str(m["com2us_id"])] = m["name"]
            n += 1
        url = page.get("next")
        print(f"  đã tải {n} monster...", end="\r")
    print(f"  đã tải {n} monster.        ")
    return n


DATA_FILE = os.path.join(HERE, "sw_monster_data.json")


def _get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "sw-tick-script"})
    with urllib.request.urlopen(req, timeout=40) as r:
        return json.load(r)


def _paged(path, label):
    url, out = API.replace("monsters/", path) + "?page=1", []
    while url:
        page = _get(url)
        out += page.get("results", [])
        print(f"  {label}: {len(out)}/{page.get('count', '?')}", end="\r")
        url = page.get("next")
    print()
    return out


def fetch_monster_data(cache):
    """Tải monster + skill từ SWARFARM, lưu gọn vào sw_monster_data.json (cho sw_analyzer.html)."""
    mons = _paged("monsters/", "monster")
    skills = _paged("skills/", "skill")
    M = {}
    for m in mons:
        cid = m.get("com2us_id")
        if not cid:
            continue
        cache[str(cid)] = m["name"]
        ls = m.get("leader_skill") or None
        M[str(cid)] = {"n": m["name"], "el": m.get("element"), "arch": m.get("archetype"),
                       "nat": m.get("natural_stars"), "aw": m.get("awaken_level"),
                       "sk": m.get("skills") or [],
                       "lead": ({"attr": ls.get("attribute"), "amt": ls.get("amount"), "area": ls.get("area"),
                                 "elem": ls.get("element")} if isinstance(ls, dict) else None)}
    S = {}
    for s in skills:
        effs = []
        for e in s.get("effects") or []:
            core = e.get("effect") if isinstance(e.get("effect"), dict) else e
            effs.append({"name": core.get("name"), "buff": core.get("is_buff"), "type": core.get("type"),
                         "chance": e.get("chance"), "aoe": e.get("aoe"), "self": e.get("self_effect"),
                         "crit": e.get("on_crit")})
        S[str(s["id"])] = {"name": s.get("name"), "slot": s.get("slot"), "cd": s.get("cooltime"),
                           "passive": s.get("passive"), "aoe": s.get("aoe"), "hits": s.get("hits"),
                           "f": s.get("multiplier_formula") or "", "scales": s.get("scales_with") or [],
                           "eff": effs}
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump({"monsters": M, "skills": S}, f, ensure_ascii=False, separators=(",", ":"))
    return len(M), len(S)


def ids_by_name(name, cache):
    """Tìm com2us_id theo tên: cache trước, sau đó hỏi SWARFARM."""
    low = name.lower()
    hits = {int(k) for k, v in cache.items() if low in v.lower()}
    try:
        for r in api_get({"name": name}).get("results", []):
            cache[str(r["com2us_id"])] = r["name"]
            hits.add(int(r["com2us_id"]))
    except Exception:
        if not hits:
            print("! Không kết nối được SWARFARM và cache chưa có tên này.")
    return hits


# ---------------- tính chỉ số ----------------
def rune_stats(rune):
    s = [0] * 13
    effs = [rune["pri_eff"], rune["prefix_eff"]] + [[e[0], e[1] + (e[3] if len(e) > 3 else 0)]
                                                   for e in rune["sec_eff"]]
    for t, v in effs:
        if t and 0 < t < 13:
            s[t] += v
    return s


def count_sets(runes):
    cnt = {}
    for r in runes:
        cnt[r["set_id"]] = cnt.get(r["set_id"], 0) + 1
    intang = cnt.pop(25, 0)
    note = ""
    # Intangible: đếm như rune wildcard để hoàn thành set còn thiếu (ưu tiên set 4)
    for _ in range(intang):
        best = None
        for sid, n in cnt.items():
            need = 4 if sid in FOUR_SETS else 2
            if n % need:
                if best is None or (sid in FOUR_SETS and best not in FOUR_SETS):
                    best = sid
        if best is not None:
            cnt[best] += 1
            note = " (Intangible tính như wildcard, kiểm tra lại trong game)"
    return cnt, note


def active(cnt, sid):
    need = 4 if sid in FOUR_SETS else 2
    return cnt.get(sid, 0) // need


def compute(u, lead=0.0, tower=0.0, mode="rta"):
    runes = u.get("runes", [])
    if isinstance(runes, dict):
        runes = list(runes.values())
    s = [0] * 13
    for r in runes:
        s = [a + b for a, b in zip(s, rune_stats(r))]
    cnt, note = count_sets(runes)
    B, HP0, ATK0, DEF0 = u["spd"], u["con"] * 15, u["atk"], u["def"]
    swift = 0.25 if active(cnt, 3) else 0.0
    t = 0.0 if mode == "rta" else tower / 100
    spd_raw = B * (1 + t + lead / 100 + swift) + s[8]
    hp_pct = s[2] + 15 * active(cnt, 1)
    def_pct = s[6] + 15 * active(cnt, 2)
    atk_pct = s[4] + 35 * active(cnt, 8)
    flat_hp = flat_atk = flat_def = 0
    for a in u.get("artifacts", []) or []:
        typ, val = a["pri_effect"][0], a["pri_effect"][1]
        if typ == 100: flat_hp += val
        elif typ == 101: flat_atk += val
        elif typ == 102: flat_def += val
    return {
        "spd_raw": spd_raw, "spd": math.ceil(spd_raw - 1e-9), "base_spd": B, "rune_spd": s[8],
        "hp": round(HP0 * (1 + hp_pct / 100) + s[1] + flat_hp),
        "atk": round(ATK0 * (1 + atk_pct / 100) + s[3] + flat_atk),
        "def": round(DEF0 * (1 + def_pct / 100) + s[5] + flat_def),
        "cr": min(100, u["critical_rate"] + s[9] + 12 * active(cnt, 4)),
        "cd": u["critical_damage"] + s[10] + 40 * active(cnt, 5),
        "res": min(100, u["resist"] + s[11] + 20 * active(cnt, 7)),
        "acc": min(100, u["accuracy"] + s[12] + 20 * active(cnt, 6)),
        "sets": cnt, "setnote": note, "nrunes": len(runes),
    }


def tick_of(spd, mode):
    tau = TICK[mode]
    return math.ceil(100 / (tau * spd / 100)) if spd > 0 else 999


def speed_for_tick(n, mode):
    return math.ceil(10000 / (TICK[mode] * n) - 1e-9)


def buffed(spd_raw, art_pct=0.0):
    return math.ceil(spd_raw * (1 + 0.3 * (1 + art_pct / 100)) - 1e-9)


# ---------------- tối ưu rune ----------------
STATS = ["spd", "hp", "def", "atk", "cr", "cd", "res", "acc"]
CAPPED = {"cr", "res", "acc"}
STAT_IN = {"spd": 8, "speed": 8, "hp%": 2, "def%": 6, "atk%": 4, "hp": 1, "atk": 3, "def": 5,
           "cr": 9, "crit": 9, "cd": 10, "res": 11, "acc": 12, "accuracy": 12}
STAT_LBL = {1: "HP", 2: "HP%", 3: "ATK", 4: "ATK%", 5: "DEF", 6: "DEF%", 8: "SPD", 9: "CR",
            10: "CD", 11: "RES", 12: "ACC"}
SET_IN = {v.lower(): k for k, v in SETS.items()}
# bonus của set 2 món: (chỉ số, giá trị theo base)
PAIR_BONUS = {1: ("hp", lambda u: u["con"] * 15 * 0.15), 2: ("def", lambda u: u["def"] * 0.15),
              4: ("cr", lambda u: 12), 6: ("acc", lambda u: 20), 7: ("res", lambda u: 20)}


def contrib(u, rune):
    s = rune_stats(rune)
    return {"spd": s[8], "hp": u["con"] * 15 * s[2] / 100 + s[1], "def": u["def"] * s[6] / 100 + s[5],
            "atk": u["atk"] * s[4] / 100 + s[3], "cr": s[9], "cd": s[10], "res": s[11], "acc": s[12]}


def base_stats(u, args):
    t = 0.0 if args.mode == "rta" else args.tower / 100
    b = {"spd": u["spd"] * (1 + t + args.lead / 100), "hp": u["con"] * 15, "def": u["def"],
         "atk": u["atk"], "cr": u["critical_rate"], "cd": u["critical_damage"],
         "res": u["resist"], "acc": u["accuracy"]}
    for a in u.get("artifacts", []) or []:
        typ, val = a["pri_effect"][0], a["pri_effect"][1]
        key = {100: "hp", 101: "atk", 102: "def"}.get(typ)
        if key:
            b[key] += val
    return b


def set_bonus(u, cnt):
    b = dict.fromkeys(STATS, 0.0)
    for sid, (k, f) in PAIR_BONUS.items():
        b[k] += f(u) * (cnt.get(sid, 0) // 2)
    if cnt.get(3, 0) >= 4: b["spd"] += u["spd"] * 0.25
    if cnt.get(8, 0) >= 4: b["atk"] += u["atk"] * 0.35
    if cnt.get(5, 0) >= 4: b["cd"] += 40
    return b


def finalize(base, tot, bon):
    st = {k: base[k] + tot[k] + bon[k] for k in STATS}
    st["spd"] = math.ceil(st["spd"] - 1e-9)
    for k in CAPPED:
        st[k] = min(100, st[k])
    return st


def parse_kv(text):
    out = {}
    for part in (text or "").split(","):
        if "=" in part:
            k, v = part.split("=", 1)
            out[k.strip().lower()] = float(v)
    return out


def rune_desc(r):
    pre = f" | innate {STAT_LBL.get(r['prefix_eff'][0])} {r['prefix_eff'][1]}" if r["prefix_eff"][0] else ""
    subs = []
    for e in r["sec_eff"]:
        g = e[3] if len(e) > 3 else 0
        subs.append(f"{STAT_LBL.get(e[0], e[0])} {e[1] + g}" + ("*" if g else "") + ("(gem)" if e[2] else ""))
    return (f"{SETS.get(r['set_id'], r['set_id'])} +{r['upgrade_curr']} | main {STAT_LBL.get(r['pri_eff'][0])} "
            f"{r['pri_eff'][1]}{pre} | " + ", ".join(subs))


def optimize(u, data, args, cache):
    import time
    base = base_stats(u, args)
    cur = u.get("runes", [])
    if isinstance(cur, dict):
        cur = list(cur.values())
    cur_tot = dict.fromkeys(STATS, 0.0)
    for r in cur:
        for k, v in contrib(u, r).items():
            cur_tot[k] += v
    cur_cnt = {}
    for r in cur:
        cur_cnt[r["set_id"]] = cur_cnt.get(r["set_id"], 0) + 1
    cur_st = finalize(base, cur_tot, set_bonus(u, cur_cnt))

    # --- set bắt buộc
    req = {}
    if args.sets and args.sets.lower() != "any":
        for nm in args.sets.split(","):
            sid = SET_IN.get(nm.strip().lower())
            if sid is None:
                sys.exit(f"Không rõ set '{nm}'. Các set: {', '.join(SETS.values())}")
            req[sid] = req.get(sid, 0) + (4 if sid in FOUR_SETS else 2)
    elif not args.sets:
        for sid, n in cur_cnt.items():
            if sid == 25: continue
            need = 4 if sid in FOUR_SETS else 2
            if n >= need:
                req[sid] = (n // need) * need
    if sum(req.values()) > 6:
        sys.exit("Tổng số rune của các set bắt buộc vượt quá 6.")

    # --- main stat slot 2/4/6
    mains = {}
    if args.mains and args.mains.lower() != "any":
        for part in args.mains.split(","):
            sl, st = part.split("=")
            mains[int(sl)] = STAT_IN[st.strip().lower()]
    elif not args.mains:
        mains = {r["slot_no"]: r["pri_eff"][0] for r in cur if r["slot_no"] in (2, 4, 6)}

    # --- ràng buộc & mục tiêu
    mins = {k: v for k, v in parse_kv(args.min).items() if k in STATS}
    if args.tick:
        mins["spd"] = max(mins.get("spd", 0), speed_for_tick(args.tick, args.mode))
    maxk = [k.strip().lower() for k in (args.max or "hp,def").split(",") if k.strip().lower() in STATS]
    w = {k: (1 / 100 if k in CAPPED else 1 / max(cur_st[k], 1)) for k in maxk}

    # --- nguồn rune
    owner = {}
    pool = []
    for r in data.get("runes", []):
        pool.append(r); owner[r["rune_id"]] = "kho"
    for r in cur:
        pool.append(r); owner[r["rune_id"]] = "đang mặc"
    if args.use_all:
        for v in data.get("unit_list", []):
            if v["unit_id"] == u["unit_id"]:
                continue
            rs = v.get("runes", [])
            rs = list(rs.values()) if isinstance(rs, dict) else rs
            for r in rs:
                pool.append(r)
                owner[r["rune_id"]] = v  # tên tra sau, chỉ cho rune được chọn
    pool = [r for r in pool if r["upgrade_curr"] >= args.min_level or owner[r["rune_id"]] == "đang mặc"]
    pool = list({r["rune_id"]: r for r in pool}.values())

    dims = sorted(set(maxk) | set(mins))
    bonus_sets = set(PAIR_BONUS) | {3, 8, 5}
    slots = []
    for sl in range(1, 7):
        c = [r for r in pool if r["slot_no"] == sl and (sl not in mains or r["pri_eff"][0] == mains[sl])]
        items = [(r, contrib(u, r)) for r in c]
        # loại rune bị rune khác cùng set "trội" hoàn toàn
        groups = {}
        for it in items:
            key = it[0]["set_id"] if (it[0]["set_id"] in req or it[0]["set_id"] in bonus_sets) else -1
            groups.setdefault(key, []).append(it)
        kept = []
        for g in groups.values():
            g.sort(key=lambda it: -sum(w.get(k, 0) * it[1][k] for k in STATS))
            front = []
            for it in g:
                vec = [it[1][k] for k in dims]
                if any(all(a >= b for a, b in zip(fv, vec)) for _, fv in front):
                    continue
                front.append((it, vec))
            kept += [it for it, _ in front]
        # giới hạn số ứng viên để chạy nhanh
        score = lambda it: sum(w.get(k, 0) * it[1][k] for k in STATS)
        sel = {}
        for keyf in [score] + [(lambda k: (lambda it: it[1][k]))(k) for k in mins]:
            for it in sorted(kept, key=keyf, reverse=True)[:args.width]:
                sel[it[0]["rune_id"]] = it
        for sid in req:
            sub = [it for it in kept if it[0]["set_id"] == sid]
            for it in sorted(sub, key=score, reverse=True)[:max(10, args.width // 3)]:
                sel[it[0]["rune_id"]] = it
        lst = sorted(sel.values(), key=score, reverse=True)
        if not lst:
            sys.exit(f"Không có rune nào hợp lệ cho slot {sl} (kiểm tra --mains / --min-level).")
        slots.append(lst)

    # cận trên cho phần còn lại
    sufmax = [dict.fromkeys(STATS, 0.0) for _ in range(7)]
    sufobj = [0.0] * 7
    for i in range(5, -1, -1):
        for k in STATS:
            sufmax[i][k] = sufmax[i + 1][k] + max(it[1][k] for it in slots[i])
        sufobj[i] = sufobj[i + 1] + max(sum(w.get(k, 0) * it[1][k] for k in STATS) for it in slots[i])
    free = 6 - sum(req.values())
    pair_best = {k: 0.0 for k in STATS}
    for sid, (k, f) in PAIR_BONUS.items():
        pair_best[k] = max(pair_best[k], f(u))
    req_bonus = set_bonus(u, req)
    allow = {k: req_bonus[k] + (free // 2) * pair_best[k] for k in STATS}
    if free >= 4 and 3 not in req: allow["spd"] += u["spd"] * 0.25
    if free >= 4 and 8 not in req: allow["atk"] += u["atk"] * 0.35
    if free >= 4 and 5 not in req: allow["cd"] += 40
    allow_obj = sum(w.get(k, 0) * allow[k] for k in STATS)

    def objective(st):
        return sum(w[k] * st[k] for k in maxk)

    best = {"val": -1e18, "pick": None, "st": None}
    deadline = time.time() + args.time
    timed_out = [False]
    used = set()

    def feasible_leaf(st):
        return all(st[k] >= v for k, v in mins.items())

    def dfs(i, tot, cnt, pick, partial_obj):
        if time.time() > deadline:
            timed_out[0] = True
            return
        rem = 6 - i
        # set còn thiếu phải lắp vừa số slot còn lại
        if sum(max(0, n - cnt.get(s, 0)) for s, n in req.items()) > rem:
            return
        for k, v in mins.items():
            if base[k] + tot[k] + sufmax[i][k] + allow[k] < v - (1 - 1e-9 if k == "spd" else 0):
                return
        if partial_obj + sufobj[i] + allow_obj + sum(w[k] * base[k] for k in maxk) <= best["val"] + 1e-12:
            return
        if i == 6:
            if any(cnt.get(s, 0) < n for s, n in req.items()):
                return
            st = finalize(base, tot, set_bonus(u, cnt))
            if feasible_leaf(st):
                val = objective(st)
                if val > best["val"]:
                    best.update(val=val, pick=list(pick), st=st)
            return
        for r, c in slots[i]:
            if r["rune_id"] in used:
                continue
            sid = r["set_id"]
            # nếu slot còn lại chỉ vừa đủ cho set bắt buộc thì rune phải thuộc set đang thiếu
            missing = sum(max(0, n - cnt.get(s, 0)) for s, n in req.items())
            if missing == rem and not (sid in req and cnt.get(sid, 0) < req[sid]):
                continue
            used.add(r["rune_id"])
            cnt[sid] = cnt.get(sid, 0) + 1
            for k in STATS: tot[k] += c[k]
            pick.append(r)
            dfs(i + 1, tot, cnt, pick, partial_obj + sum(w.get(k, 0) * c[k] for k in STATS))
            pick.pop()
            for k in STATS: tot[k] -= c[k]
            cnt[sid] -= 1
            used.discard(r["rune_id"])

    # build hiện tại làm mốc ban đầu nếu thỏa điều kiện
    if len(cur) == 6 and feasible_leaf(cur_st) and all(cur_cnt.get(s, 0) >= n for s, n in req.items()) \
            and all(r["pri_eff"][0] == mains.get(r["slot_no"], r["pri_eff"][0]) for r in cur):
        best.update(val=objective(cur_st), pick=sorted(cur, key=lambda r: r["slot_no"]), st=cur_st)
    dfs(0, dict.fromkeys(STATS, 0.0), {}, [], 0.0)

    # ----- in kết quả
    print("\n--- TỐI ƯU RUNE ---")
    print(f"Set bắt buộc: {', '.join(f'{SETS[s]} {n}' for s, n in req.items()) or 'không'} | "
          f"Main: {', '.join(f'slot{s}={STAT_LBL[m]}' for s, m in sorted(mains.items())) or 'tự do'}")
    print(f"Điều kiện tối thiểu: {', '.join(f'{k.upper()}≥{v:g}' for k, v in mins.items()) or 'không'} | "
          f"Tối đa: {', '.join(k.upper() for k in maxk)}")
    if best["pick"] is None:
        print("=> Không tìm được bộ rune thỏa điều kiện. Thử nới --min/--tick, đổi --sets, hoặc thêm --use-all.")
        return
    st = best["st"]
    print(f"\n{'Chỉ số':<6}{'Hiện tại':>10}{'Tối ưu':>10}{'Chênh':>9}")
    for k in STATS:
        a, b = cur_st[k], st[k]
        print(f"{k.upper():<6}{round(a):>10,}{round(b):>10,}{round(b - a):>+9,}")
    print(f"Tick {args.mode.upper()}: {tick_of(cur_st['spd'], args.mode)} -> {tick_of(st['spd'], args.mode)}")
    cnt = {}
    for r in best["pick"]:
        cnt[r["set_id"]] = cnt.get(r["set_id"], 0) + 1
    print(f"Set mới: {fmt_sets(cnt)}")
    cur_by_slot = {r["slot_no"]: r for r in cur}
    changes = 0
    print()
    for r in sorted(best["pick"], key=lambda r: r["slot_no"]):
        old = cur_by_slot.get(r["slot_no"])
        if old and old["rune_id"] == r["rune_id"]:
            print(f"Slot {r['slot_no']}: giữ nguyên")
            continue
        changes += 1
        src = owner[r["rune_id"]]
        if isinstance(src, dict):
            src = f"lấy từ {name_of(src['unit_master_id'], cache)} ({ELEM.get(src.get('attribute'), '?')})"
        print(f"Slot {r['slot_no']}: LẮP [{src}] {rune_desc(r)}")
        print(f"         thay cho: {rune_desc(old) if old else '(đang trống)'}")
    if changes == 0:
        print("=> Bộ rune hiện tại đã là tốt nhất với điều kiện này.")
    if timed_out[0]:
        print(f"\n! Hết thời gian {args.time:g}s: đây là kết quả tốt nhất tìm được, có thể chưa tối ưu tuyệt đối "
              f"(tăng --time để tìm kỹ hơn).")
    print("(* = đã grind, (gem) = đã gem. Chỉ số gồm main artifact; không tính skill/buff.)")


# ---------------- hiển thị ----------------
def fmt_sets(cnt):
    parts = []
    for sid, n in sorted(cnt.items(), key=lambda x: -x[1]):
        nm = SETS.get(sid, str(sid))
        need = 4 if sid in FOUR_SETS else 2
        parts.append(f"{nm} {n}" + ("" if n >= need else " (lẻ)"))
    return ", ".join(parts) or "không có rune"


def show(u, name, args):
    st = compute(u, args.lead, args.tower, args.mode)
    tk = tick_of(st["spd"], args.mode)
    nxt = speed_for_tick(tk - 1, args.mode) if tk > 1 else None
    elem = ELEM.get(u.get("attribute"), "?")
    print(f"\n=== {name} ({elem}) | {u['class']}★ lv{u['unit_level']} | id {u['unit_id']}")
    print(f"  SPD {st['spd']}  (base {st['base_spd']} + rune {st['rune_spd']}"
          f"{', lead ' + str(args.lead) + '%' if args.lead else ''}"
          f"{', tower ' + str(args.tower) + '%' if args.tower and args.mode != 'rta' else ''})")
    line = f"  Tick {args.mode.upper()}: {tk}"
    if nxt:
        line += f"  -> cần {nxt} SPD (+{nxt - st['spd']}) để lên tick {tk - 1}"
    print(line)
    if args.buff:
        b = buffed(st["spd_raw"], args.buff_art)
        print(f"  Có speed buff: SPD {b}, tick {tick_of(b, args.mode)}")
    print(f"  HP {st['hp']:,}  ATK {st['atk']:,}  DEF {st['def']:,}")
    print(f"  CR {st['cr']}%  CD {st['cd']}%  RES {st['res']}%  ACC {st['acc']}%")
    print(f"  Set: {fmt_sets(st['sets'])}{st['setnote']}"
          + ("" if st["nrunes"] == 6 else f"   ! chỉ có {st['nrunes']}/6 rune"))


def find_json(path):
    if path:
        return path
    files = [f for f in glob.glob(os.path.join(HERE, "*.json")) if not f.endswith("sw_names_cache.json")]
    files += glob.glob(os.path.join(os.getcwd(), "*-*.json"))
    files = [f for f in set(files) if not f.endswith("sw_names_cache.json")]
    if not files:
        sys.exit("Không tìm thấy file .json. Đặt script cạnh file SWEX hoặc dùng -f <file>.")
    return max(files, key=os.path.getmtime)


def main():
    p = argparse.ArgumentParser(description="Tính tick & chỉ số monster từ file SWEX")
    p.add_argument("-f", "--file", help="file .json của SWEX (mặc định: file mới nhất cùng thư mục)")
    p.add_argument("-n", "--name", help="tên monster (tiếng Anh, theo SWARFARM), vd Okeanos")
    p.add_argument("-e", "--element", help="lọc hệ: water/fire/wind/light/dark")
    p.add_argument("--mode", choices=TICK.keys(), default="rta")
    p.add_argument("--lead", type=float, default=0, help="speed lead %% (vd 24)")
    p.add_argument("--tower", type=float, default=0, help="Sky Tribe Totem %% (không áp dụng RTA)")
    p.add_argument("--buff", action="store_true", help="tính thêm khi có speed buff (+30%%)")
    p.add_argument("--buff-art", type=float, default=0, help="artifact 'Increase SPD Effect' %%")
    p.add_argument("--top", type=int, help="liệt kê N con nhanh nhất")
    p.add_argument("--min-stars", type=int, default=6, help="chỉ tính monster từ N★ (mặc định 6)")
    p.add_argument("--names", action="store_true", help="tải tên + dữ liệu skill monster từ SWARFARM (sw_names_cache.json, sw_monster_data.json)")
    g = p.add_argument_group("tối ưu rune (--opt)")
    g.add_argument("--opt", action="store_true", help="tìm bộ rune tốt nhất cho monster")
    g.add_argument("--max", help="chỉ số cần tối đa, vd hp,def (mặc định hp,def)")
    g.add_argument("--min", help="điều kiện tối thiểu, vd spd=250,res=100,acc=85")
    g.add_argument("--tick", type=int, help="tick muốn đạt (tự đổi ra speed theo --mode)")
    g.add_argument("--sets", help="set bắt buộc, vd Violent,Will | any (mặc định: giữ set hiện tại)")
    g.add_argument("--mains", help="main slot 2/4/6, vd 2=spd,4=hp%%,6=def%% | any (mặc định: giữ main hiện tại)")
    g.add_argument("--use-all", action="store_true", help="cho phép lấy rune từ monster khác (mặc định: chỉ kho + rune đang mặc)")
    g.add_argument("--min-level", type=int, default=12, help="chỉ dùng rune từ +N (mặc định 12)")
    g.add_argument("--width", type=int, default=40, help="số ứng viên mỗi slot (lớn = kỹ hơn, chậm hơn)")
    g.add_argument("--time", type=float, default=30, help="giới hạn thời gian tìm (giây)")
    args = p.parse_args()

    if args.names:
        cache = load_cache()
        print("Đang tải dữ liệu monster + skill từ SWARFARM (khoảng 1-3 phút)...")
        try:
            nm, ns = fetch_monster_data(cache)
        except Exception as e:
            sys.exit(f"Lỗi khi tải: {e}")
        save_cache(cache)
        print(f"Đã lưu {len(cache)} tên vào {CACHE}")
        print(f"Đã lưu {nm} monster, {ns} skill vào {DATA_FILE}")
        print("Mở sw_analyzer.html và chọn thêm file sw_monster_data.json.")
        return

    path = find_json(args.file)
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    units = data.get("unit_list", [])
    cache = load_cache()
    print(f"File: {os.path.basename(path)} | {len(units)} monster | mode {args.mode.upper()}")

    if args.top:
        pool = [u for u in units if u["class"] >= args.min_stars and u.get("runes")]
        pool.sort(key=lambda u: compute(u, args.lead, args.tower, args.mode)["spd"], reverse=True)
        print(f"\nTop {args.top} nhanh nhất ({args.min_stars}★+, đã có rune):")
        for i, u in enumerate(pool[:args.top], 1):
            st = compute(u, args.lead, args.tower, args.mode)
            nm = name_of(u["unit_master_id"], cache)
            print(f"{i:>3}. {nm:<24} {ELEM.get(u.get('attribute'), '?'):<6} SPD {st['spd']:>3}"
                  f"  tick {tick_of(st['spd'], args.mode):>2}  HP {st['hp']:>6,}  DEF {st['def']:>5,}")
        save_cache(cache)
        return

    name = args.name or input("Tên monster (tiếng Anh, vd Okeanos): ").strip()
    if not name:
        return
    ids = ids_by_name(name, cache)
    sel = [u for u in units if u["unit_master_id"] in ids]
    if args.element:
        e = ELEM_IN.get(args.element.lower())
        sel = [u for u in sel if u.get("attribute") == e]
    if not sel:
        print("Không tìm thấy monster này trong tài khoản (kiểm tra chính tả tên tiếng Anh).")
    sel = sorted(sel, key=lambda u: -compute(u, args.lead, args.tower, args.mode)["spd"])
    if args.opt and len(sel) > 1:
        print(f"Có {len(sel)} con trùng tên, tối ưu con nhanh nhất. Dùng -e <hệ> để chọn con khác.")
        sel = sel[:1]
    for u in sel:
        show(u, name_of(u["unit_master_id"], cache), args)
        if args.opt:
            optimize(u, data, args, cache)
    save_cache(cache)
    if not args.name and sys.stdin.isatty():
        input("\nNhấn Enter để thoát...")


if __name__ == "__main__":
    main()
