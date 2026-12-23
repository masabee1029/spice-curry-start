#!/usr/bin/env python3
"""AIデザイン実践ラボ: content/*.md から docs/ に静的サイトを生成する。

記事の書式（content/YYYY-MM-DD-slug.md）:
    ---
    title: 記事タイトル
    description: 120字程度の要約
    category: 基本 / 作り方 / 道具 / 著作権 / 印刷
    ---
    本文（Markdown の簡易版: ## 見出し, - 箇条書き, 1. 番号, **太字**, [文字](URL), | 表 |）
    商品ボタン: [[shop:検索キーワード|表示名]]　宿のボタン: [[travel:地名や会場名|表示名]]
    作例・図: [[fig:ファイル名|説明文|ai または draw]]（assets/fig/ の画像を記事の中に出す。ai は「AIで作成した作例」、draw は「説明用の図」と表示）
    動くグラフ: [[chart:種類|題名|ラベル=数値, ラベル=数値|単位|出典や注記]]（種類: bar / counter / donut / line。
    画面に入ると棒が伸びる・数字が数え上がる・円が回り込む・線が描かれる。「もう一度」ボタンと表で見る欄つき。数値は本当のものだけ）

site.json の任意項目: featured（「はじめての方へ」に出す記事の slug の並び）、profile_name /
profile_html（サイドバーと著者ボックス。無ければ about_html の2段落目）、category_slugs（{"カテゴリ名": "url用の英字"}）、
next_step_html（全記事の末尾＝まとめの後に出す「次の一歩」ボックス。読者の小さな一歩・問いかけ・感謝）
hero_html（トップの見出し部分を差し替える HTML。{N_ARTICLES} {N_CATS} は記事数・カテゴリ数に置き換え）、extra_css（追加の CSS）、font_import（先頭に置く @import の CSS。サイトごとの文字）、article_js（記事ページの最後に入れる script。2026-10-27）、category_head_html（カテゴリページの見出し。{CAT} {N} {NO} {N_CATS} {N_ALL} {NEW} {INTRO} {OTHERS}）、category_intros（{"カテゴリ名": "紹介文"}）、category_js（カテゴリページの最後に入れる script）
ads_extra_html（about の「広告について」に足す HTML）、asp_names（プライバシーポリシーの広告欄に足す名前。例「・バリューコマース」）
"""
import hashlib, html, json, os, re, shutil, urllib.parse
from datetime import date

ROOT = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(ROOT, "config.json"), encoding="utf-8"))
OUT = os.path.join(ROOT, "docs")
SITE = CFG["site_url"].rstrip("/") + "/"
NAME = CFG["site_name"]
SITECFG = json.load(open(os.path.join(ROOT, "site.json"), encoding="utf-8"))

# ---------- アフィリエイトリンク ----------
def amazon_link(q):
    url = "https://www.amazon.co.jp/s?k=" + urllib.parse.quote_plus(q)
    if CFG.get("amazon_tag"):
        url += "&tag=" + CFG["amazon_tag"]
    return url

def rakuten_link(q):
    search = "https://search.rakuten.co.jp/search/mall/" + urllib.parse.quote(q) + "/"
    if CFG.get("rakuten_affiliate_id"):
        return ("https://hb.afl.rakuten.co.jp/hgc/" + CFG["rakuten_affiliate_id"] +
                "/?pc=" + urllib.parse.quote(search, safe=""))
    return search

def travel_link(q):
    dest = "https://kw.travel.rakuten.co.jp/keyword/Search.do?f_keyword=" + urllib.parse.quote(q)
    if CFG.get("rakuten_affiliate_id"):
        return ("https://hb.afl.rakuten.co.jp/hgc/" + CFG["rakuten_affiliate_id"] +
                "/?pc=" + urllib.parse.quote(dest, safe=""))
    return dest

def travel_box(q, label):
    e = html.escape
    return ('<div class="shop"><div class="shop-name">%s</div>'
            '<a class="btn rkt" rel="nofollow sponsored noopener" target="_blank" href="%s">楽天トラベルで宿を探す</a></div>'
            % (e(label), e(travel_link(q))))

def shop_box(q, label):
    e = html.escape
    return ('<div class="shop"><div class="shop-name">%s%s</div>'
            '<a class="btn amz" rel="nofollow sponsored noopener" target="_blank" href="%s">Amazonで見る</a>'
            '<a class="btn rkt" rel="nofollow sponsored noopener" target="_blank" href="%s">楽天で見る</a></div>'
            % (e(label), refs_html(q), e(amazon_link(q)), e(rakuten_link(q))))

# ---------- 参考商品（Amazon・楽天の売れ筋から。site.json の refs、2026-10-20 追加） ----------
REFS = SITECFG.get("refs", {})

# ---------- 楽天の商品画像（2026-12-04 本人指示「画像で商品がわかりやすく」。楽天アフィリエイトの商品リンク作成と同じ形のコード） ----------
# site.json の rk_items {参考商品の名前: {"url": 商品ページ, "img": 画像URL, "me": ショップID, "item": 商品ID}}。画像は保存せず、楽天の配信 URL をそのまま使う
RK_ITEMS = SITECFG.get("rk_items", {})
RK_AFF = SITECFG.get("rk_item_aff", "")
RK_UT = "eyJwYWdlIjoiaXRlbSIsInR5cGUiOiJwaWN0Iiwic2l6ZSI6IjEyOHgxMjgiLCJuYW0iOjEsIm5hbXAiOiJyaWdodCIsImNvbSI6MSwiY29tcCI6ImRvd24iLCJwcmljZSI6MSwiYm9yIjoxLCJjb2wiOjEsImJidG4iOjEsInByb2QiOjAsImFtcCI6ZmFsc2V9"

def rk_imgs(items):
    """参考商品のうち、楽天で同じ商品が見つかったものの画像を最大 3 枚。押すと楽天の商品ページへ。"""
    if not (RK_ITEMS and RK_AFF):
        return ""
    e = html.escape
    rid = CFG.get("rakuten_affiliate_id") or ""
    mid = ("/" + rid.split("/", 1)[1]) if "/" in rid else "/"
    out = []
    for it in items:
        r = RK_ITEMS.get(it["name"])
        if not r or len(out) >= 3:
            continue
        href = ("https://hb.afl.rakuten.co.jp/ichiba/" + RK_AFF + mid + "?pc=" + urllib.parse.quote(r["url"], safe="")
                + "&link_type=pict&ut=" + RK_UT)
        src = ("https://hbb.afl.rakuten.co.jp/hgb/" + RK_AFF + "/?me_id=" + str(r["me"]) + "&item_id=" + str(r["item"])
               + "&pc=" + urllib.parse.quote(r["img"] + "?_ex=128x128", safe="") + "&s=128x128&t=pict")
        out.append('<a href="%s" target="_blank" rel="nofollow sponsored noopener"><img loading="lazy" src="%s" onerror="this.parentNode.remove()" width="128" height="128" border="0" alt="%s" title="%s"></a>'
                   % (e(href), e(src), e(it["name"]), e(it["name"])))
    if not out:
        return ""
    return '<span class="rkimgs">%s<small>画像を押すと楽天市場の商品ページが開きます</small></span>' % "".join(out)

def refs_html(q):
    """ボタンの前に出す「参考：人気の商品名」。Amazon で選んだものは Amazon 検索へ、楽天で選んだもの（src: 楽天）は楽天検索へつなぐ。"""
    items = REFS.get(q) or []
    if not items:
        return ""
    e = html.escape
    groups = []
    for src, fn in (("Amazon", amazon_link), ("楽天", rakuten_link)):
        its = [it for it in items if (it.get("src") or "Amazon") == src][:SITECFG.get("refs_max") or None]
        if its:
            groups.append('%s：%s' % (src, "・".join('<a rel="nofollow sponsored noopener" target="_blank" href="%s">%s</a>'
                          % (e(fn(it.get("q") or it["name"])), e(it["name"])) for it in its)))
    return '<span class="ref">参考（%s）：%s</span>' % (e(REFS.get("_label", "人気")), "　／　".join(groups)) + rk_imgs(items)

# ---------- カテゴリ別のおすすめ（全ページに出すアフィリエイト誘導） ----------
IMAGES = bool(SITECFG.get("images")) and os.path.exists(os.path.join(ROOT, "make_images.py"))
# AI 画像の明記（2026-10-29 本人指示。wiki「生成AI・AI画像の炎上を防ぐ」決まり 1）
# no_ai_images: 図形と文字だけの予備画像に差し替えた記事の slug（画像生成AIで作り直さない印も兼ねる）
# header_ai: ヘッダー画像が画像生成AI製なら true（既定 true）
NO_AI = set(SITECFG.get("no_ai_images", []))

def eyecatch_is_ai(slug):
    """assets/articles/<slug>.jpg があり、no_ai_images に無ければ AI で作った画像（無ければ図形と文字の予備画像）"""
    return IMAGES and slug not in NO_AI and os.path.exists(os.path.join(ROOT, "assets", "articles", slug + ".jpg"))

def eyecatch_alt(a):
    return ("AIで作成したイメージ画像：%s" if eyecatch_is_ai(a["slug"]) else "%s（図形と文字で作ったイメージ画像）") % a["title"]

AI_NOTE = "この記事は下書きにAIを使い、内容は運営者が公式情報で確認しています。"
AI_NOTE_IMG = "画像はAIで作成したイメージです。"
PR_LINE = "※この記事はプロモーション（広告）を含みます"
PICKS = {k: [tuple(x) for x in v] for k, v in SITECFG["picks"].items()}
DEFAULT_PICKS = [tuple(x) for x in SITECFG["default_picks"]]

# site.json の任意キー（2026-10-30 追加）: pick_btn [Amazon の文字, 楽天の文字]、picks_foot（箱の最後の一言・問い）、refs_max（参考の本を店ごとに何冊まで）
PICK_BTN = SITECFG.get("pick_btn") or ["Amazon", "楽天"]

# 記事ごとの商品（2026-11-23 追加）: site.json の article_picks {slug: [[q, 表示名, 一言], ...]} があれば、カテゴリの商品の代わりに使う
ARTICLE_PICKS = {k: [tuple(x) for x in v] for k, v in SITECFG.get("article_picks", {}).items()}

def picks_box(cat, title, compact=False, slug=None):
    e = html.escape
    lst = ARTICLE_PICKS.get(slug) or PICKS.get(cat, DEFAULT_PICKS)
    items = "".join(
        '<div class="pick"><div><strong>%s</strong><span>%s</span>%s</div>'
        '<a class="btn amz" rel="nofollow sponsored noopener" target="_blank" href="%s">%s</a>'
        '<a class="btn rkt" rel="nofollow sponsored noopener" target="_blank" href="%s">%s</a></div>'
        % (e(label), e(note), refs_html(q), e(amazon_link(q)), e(PICK_BTN[0]), e(rakuten_link(q)), e(PICK_BTN[1]))
        for q, label, note in (lst[:2] if compact else lst))
    foot = '<p class="picks-foot">%s</p>' % e(SITECFG["picks_foot"]) if SITECFG.get("picks_foot") and not compact else ""
    return '<div class="picks"><div class="picks-h">%s</div>%s%s</div>' % (e(title), items, foot)

# ---------- ASP の提携広告（site.json の vc_ads＝バリューコマース、a8_ads＝A8.net。2026-10-23 追加） ----------
VC_ADS = SITECFG.get("vc_ads", []) + SITECFG.get("a8_ads", [])

def ad_facts(a):
    """広告の事実（site.json の facts / not_for / checked。公式ページで確かめたものだけ書く。無ければ何も出さない。2026-12-13 追加）"""
    e = html.escape
    if not a.get("facts"):
        return ""
    return '<ul class="adfacts">%s</ul>%s%s' % (
        "".join("<li>%s</li>" % e(x) for x in a["facts"]),
        '<span class="adnot">%s</span>' % e(a["not_for"]) if a.get("not_for") else "",
        '<span class="adchk">%s</span>' % e(a["checked"]) if a.get("checked") else "")

def ads_for(cat, slug=""):
    """出す広告を決める。site.json の ad_map に記事があれば、書いてある広告だけをその順で出す（[] なら出さない）。
    読む人の困りごとに合わない広告を出さないため、記事ごとに決める（2026-12-23）。無い記事はカテゴリで選び、知らせる。"""
    m = SITECFG.get("ad_map", {})
    live = [a for a in VC_ADS if a.get("url")]
    if slug in m:
        out = []
        for x in m[slug]:
            name, note = (x, None) if isinstance(x, str) else x
            a = next((a for a in live if a["name"] == name), None)
            if a is None:
                raise SystemExit("ad_map の広告名が見つからない: %s（%s）" % (name, slug))
            out.append(dict(a, note=note) if note else a)
        return out[:4]
    print("[ad_map] 未設定の記事（カテゴリで選んだ）: %s" % slug)
    return [a for a in live if (slug in a["slugs"] if a.get("slugs") else False) or (cat in a.get("cats", []) if a.get("slugs") else (not a.get("cats") or cat in a["cats"]))][:4]

def vc_box(cat, slug=""):
    """記事のカテゴリに合う ASP 広告（cats が空なら全記事）を最大3件。広告がなければ何も出さない。"""
    e = html.escape
    ads = ads_for(cat, slug)
    if not ads:
        return ""
    # バナー画像は 1 つの枠に 1 枚まで（並べすぎると記事が読みにくくなるため。画像つきの最初の広告だけ）
    first_b = next((x for x in ads if x.get("banner_html")), None)
    items = "".join(
        '<div class="pick"><div><strong>%s</strong><span>%s</span>%s</div>'
        '<a class="btn vc" rel="nofollow sponsored noopener" target="_blank" href="%s">%s</a>%s%s</div>'
        % (e(a["name"]), e(a.get("note", "")), ad_facts(a), e(a["url"]), e(a.get("btn", "公式サイトを見る")),
           '<img src="%s" height="1" width="1" alt="" style="border:0">' % e(a["beacon"]) if a.get("beacon") else "",
           # 2026-12-04 本人指示: 広告主の正規バナー画像（ASP の管理画面のコードそのまま）を枠の下に出す
           '<div class="adimg">%s</div>' % a["banner_html"] if a is first_b else "")
        for a in ads)
    return '<div class="picks"><div class="picks-h">%s</div>%s</div>' % (e(SITECFG.get("vc_title", "あわせて使えるサービス")), items)


# ---------- 著者の本（site.json の book_box。2026-10-25 本人指示「Kindle の本をサイトで紹介」） ----------
def book_box(up="../"):
    """まとめの前に出す「著者の本」枠。自分の本だと分かる見出しにする（ステマ規制）。本文の転載はしない。"""
    b = SITECFG.get("book_box")
    if not b or not b.get("asin"):
        return ""
    e = html.escape
    url = "https://www.amazon.co.jp/dp/%s" % b["asin"] + (("?tag=" + CFG["amazon_tag"]) if CFG.get("amazon_tag") else "")
    img = ('<img class="book-cover" loading="lazy" src="%simg/%s" alt="%s の表紙">' % (up, e(b["cover"]), e(b["title"]))) if b.get("cover") else ""
    return ('<div class="picks book"><div class="picks-h">%s</div><div class="book-row">%s<div class="book-txt"><strong>%s</strong>'
            '<span>%s</span><span class="book-note">%s</span>'
            '<a class="btn amz" rel="nofollow sponsored noopener" target="_blank" href="%s">%s</a></div></div></div>'
            % (e(b.get("heading", "著者の本")), img, e(b["title"]), e(b.get("sub", "")), e(b.get("note", "")), e(url), e(b.get("btn", "Amazonで見る（Kindle）"))))

# ---------- Markdown（簡易） ----------
def inline(s):
    s = html.escape(s, quote=False)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"`(.+?)`", r"<code>\1</code>", s)
    def link(m):
        url = m.group(2)
        ext = url.startswith("http")
        return '<a href="%s"%s>%s</a>' % (url, ' target="_blank" rel="noopener"' if ext else "", m.group(1))
    return re.sub(r"\[([^\]]+)\]\(([^)]+)\)", link, s)

GLOSSARY = json.load(open(os.path.join(ROOT, "glossary.json"), encoding="utf-8")) if os.path.exists(os.path.join(ROOT, "glossary.json")) else {}

# ---------- 動くグラフ（[[chart:...]]） ----------
CHART_JS = """<script>(function(){if(window.__kxc)return;window.__kxc=1;var R=matchMedia("(prefers-reduced-motion: reduce)").matches;
function num(el,go){var n=+el.dataset.v,d=(el.dataset.v.split(".")[1]||"").length,t0=null;if(R||!go){el.textContent=n.toLocaleString("ja-JP",{minimumFractionDigits:d,maximumFractionDigits:d});return}
function st(ts){if(!t0)t0=ts;var p=Math.min((ts-t0)/1400,1);el.textContent=(n*(1-Math.pow(1-p,3))).toLocaleString("ja-JP",{minimumFractionDigits:d,maximumFractionDigits:d});if(p<1)requestAnimationFrame(st)}requestAnimationFrame(st);setTimeout(function(){el.textContent=n.toLocaleString("ja-JP",{minimumFractionDigits:d,maximumFractionDigits:d})},1600)}
function play(c){c.classList.remove("in");void c.offsetWidth;c.classList.add("in");c.querySelectorAll("[data-v]").forEach(function(e){num(e,true)})}
document.querySelectorAll(".kxc").forEach(function(c){var b=c.querySelector(".kxc-re");if(b)b.addEventListener("click",function(){play(c)});
if(R||!("IntersectionObserver" in window)){c.classList.add("in");return}c.classList.add("ready");
var io=new IntersectionObserver(function(es){es.forEach(function(e){if(e.isIntersecting){io.unobserve(c);play(c)}})},{threshold:.35});io.observe(c)})})();</script>"""

CHART_CSS = """
.kxc{--s1:#2a78d6;--s2:#eb6834;--s3:#1baf7a;--s4:#eda100;--bar:var(--accent);border:1px solid var(--line);border-radius:16px;background:var(--card);padding:18px 18px 12px;margin:24px 0}
@media (prefers-color-scheme:dark){.kxc{--s1:#3987e5;--s2:#d95926;--s3:#199e70;--s4:#c98500}}
.kxc-h{display:flex;justify-content:space-between;align-items:baseline;gap:8px;margin-bottom:12px}.kxc-h strong{font-size:16px}
.kxc-re{font-size:12px;border:1px solid var(--line);background:var(--soft);color:var(--fg);border-radius:99px;padding:3px 10px;cursor:pointer;white-space:nowrap}
.kxc-note{font-size:12px;color:var(--muted);margin:8px 0 0}
.kxc details{font-size:13px;margin-top:6px}.kxc details summary{cursor:pointer;color:var(--muted)}
.kxc-row{display:grid;grid-template-columns:minmax(80px,30%) 1fr auto;gap:10px;align-items:center;margin:8px 0;font-size:14px}
.kxc-track{height:14px;border-radius:0 4px 4px 0;background:transparent;border-left:1px solid var(--muted);position:relative}
.kxc-fill{display:block;height:100%;width:var(--w);background:var(--bar);border-radius:0 4px 4px 0;transition:width 1.4s cubic-bezier(.2,.8,.2,1)}
.kxc.ready .kxc-fill{width:0}.kxc.ready.in .kxc-fill{width:var(--w)}
.kxc-row:hover .kxc-fill{filter:brightness(1.12)}
.kxc-val{font-variant-numeric:tabular-nums;font-weight:700;min-width:3em;text-align:right}
.kxc-cnt{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:10px}
.kxc-cnt div{text-align:center;background:var(--soft);border-radius:12px;padding:14px 6px}
.kxc-cnt b{display:block;font-size:clamp(28px,5vw,40px);line-height:1.15;font-variant-numeric:tabular-nums}.kxc-cnt>div>span{font-size:12px;color:var(--muted)}
.kxc-donut{display:flex;flex-wrap:wrap;gap:16px;align-items:center}.kxc-donut svg{width:170px;height:170px;flex:0 0 auto}
.kxc-seg{fill:none;stroke-width:22;transition:stroke-dasharray 1.2s ease-out}
.kxc.ready:not(.in) .kxc-seg{stroke-dasharray:0 1000!important;transition:none}.kxc.ready.in .kxc-seg{transition-delay:var(--d)}
.kxc-leg{list-style:none;padding:0;margin:0;font-size:14px}.kxc-leg li{display:flex;gap:8px;align-items:center;margin:4px 0}.kxc-leg i{width:12px;height:12px;border-radius:3px;background:var(--c);flex:0 0 auto}
.kxc-line svg{width:100%;height:auto;overflow:visible}.kxc-path{fill:none;stroke:var(--bar);stroke-width:2;stroke-linejoin:round;stroke-dasharray:1;stroke-dashoffset:0;transition:stroke-dashoffset 1.6s ease-in-out}
.kxc.ready .kxc-path{stroke-dashoffset:1}.kxc.ready.in .kxc-path{stroke-dashoffset:0}
.kxc-dot{fill:var(--bar);stroke:var(--card);stroke-width:2}.kxc-dot:hover{r:6}
.kxc-ax{stroke:var(--line);stroke-width:1}.kxc-t{font-size:11px;fill:var(--muted)}.kxc-tv{font-size:12px;fill:var(--fg);font-weight:700}
.kxc-col{display:flex;gap:6px;align-items:flex-end;height:260px;border-bottom:2px solid var(--muted);padding-top:26px;margin-top:8px}
.kxc-cg{flex:1 1 0;min-width:0;height:100%;display:flex;flex-direction:column;justify-content:flex-end;position:relative}
.kxc-cbs{flex:1;display:flex;gap:3px;align-items:flex-end;justify-content:center}
.kxc-cb{flex:1 1 0;max-width:46px;height:var(--h);background:var(--s1);border-radius:5px 5px 0 0;position:relative;transition:height 1.2s cubic-bezier(.2,.8,.2,1)}
.kxc-cb.s2{background:var(--s2)}.kxc.ready .kxc-cb{height:0}.kxc.ready.in .kxc-cb{height:var(--h)}
.kxc-cb b{position:absolute;bottom:100%;left:50%;transform:translateX(-50%);font-size:11px;font-variant-numeric:tabular-nums;white-space:nowrap;padding-bottom:2px}
.kxc-cb.s2 b{bottom:calc(100% + 13px)}
.kxc-cl{position:absolute;top:100%;left:0;right:0;text-align:center;font-size:11px;line-height:1.3;padding-top:6px}
.kxc-col+.kxc-note{margin-top:46px}.kxc-cleg{display:flex;gap:14px;flex-wrap:wrap;font-size:13px}
@media (prefers-reduced-motion:reduce){.kxc *{transition:none!important}}
"""

def chart_box(kind, title, data, unit="", note=""):
    e = html.escape
    pts = []
    for part in re.split(r"[,、，]\s*", data.strip()):
        if "=" in part:
            k, v = part.rsplit("=", 1)
            pts.append((k.strip(), v.strip().replace(",", "")))
    if not pts:
        return ""
    vals = [float(v.split("/")[0]) if re.match(r"^[\d.]", v) else 0.0 for _, v in pts]
    u = e(unit)
    fmt = lambda v: "{:,}".format(float(v)).rstrip("0").rstrip(".") if "." in v else "{:,}".format(int(float(v)))
    nv = lambda v: '<span data-v="%s">%s</span>' % (e(v), fmt(v))
    if kind == "col":
        # 縦の棒グラフ（2026-12-18 本人指示「棒グラフは？」）。「ラベル=値1/値2」で2本組、先頭の「系列=名前1/名前2」が凡例
        ser, rows = [], []
        for k, v in pts:
            if k == "系列": ser = v.split("/"); continue
            rows.append((k, v.split("/")))
        allv = [float(x) for _, vs in rows for x in vs]; mx = max(allv) or 1
        lo_, hi_ = min(allv), max(allv)
        cols = ""
        for k, vs in rows:
            bars = "".join('<span class="kxc-cb s%d%s" style="--h:%.1f%%" title="%s%s：%s%s"><b>%s</b></span>'
                           % (n + 1, " lo" if float(x) == lo_ else (" hi" if float(x) == hi_ else ""), 100 * float(x) / mx, e(k), ("・" + e(ser[n])) if n < len(ser) else "", fmt(x), u, nv(x))
                           for n, x in enumerate(vs))
            cols += '<div class="kxc-cg"><div class="kxc-cbs">%s</div><span class="kxc-cl">%s</span></div>' % (bars, e(k))
        leg = ('<ul class="kxc-leg kxc-cleg">%s</ul>' % "".join('<li><i style="--c:var(--s%d)"></i>%s</li>' % (n + 1, e(x)) for n, x in enumerate(ser))) if ser else ""
        body = '%s<div class="kxc-col" role="img" aria-label="%s">%s</div><p class="kxc-note">単位：%s</p>' % (leg, e(title), cols, u)
        table = '<details><summary>数字を表で見る</summary><div class="tbl"><table><tr><th>項目</th>%s</tr>%s</table></div></details>' % (
            "".join("<th>%s</th>" % e(x) for x in ser) if ser else "<th>数値</th>",
            "".join("<tr><td>%s</td>%s</tr>" % (e(k), "".join("<td>%s%s</td>" % (fmt(x), u) for x in vs)) for k, vs in rows))
        return ('<figure class="kxc"><div class="kxc-h"><strong>%s</strong><button type="button" class="kxc-re">もう一度</button></div>%s%s%s</figure>'
                % (e(title), body, ('<p class="kxc-note">%s</p>' % inline(note)) if note else "", table))
    if kind == "counter":
        body = '<div class="kxc-cnt">%s</div>' % "".join('<div><b>%s<small style="font-size:.45em">%s</small></b><span>%s</span></div>' % (nv(v), u, e(k)) for k, v in pts)
    elif kind == "donut":
        tot = sum(vals) or 1
        C, acc, segs, leg = 2 * 3.14159 * 60, 0.0, [], []
        for n, ((k, v), f) in enumerate(zip(pts[:4], vals[:4])):
            L = C * f / tot
            segs.append('<circle class="kxc-seg" cx="85" cy="85" r="60" style="stroke:var(--s%d);stroke-dasharray:%.2f %.2f;stroke-dashoffset:%.2f;--d:%.1fs" transform="rotate(-90 85 85)"><title>%s %s%s（%.0f%%）</title></circle>'
                        % (n + 1, max(L - 2, 0), C, -acc, n * 0.25, e(k), e(v), u, 100 * f / tot))
            leg.append('<li><i style="--c:var(--s%d)"></i>%s <b>%s%s</b>（%.0f%%）</li>' % (n + 1, e(k), nv(v), u, 100 * f / tot))
            acc += L
        body = '<div class="kxc-donut"><svg viewBox="0 0 170 170" role="img" aria-label="%s">%s</svg><ul class="kxc-leg">%s</ul></div>' % (e(title), "".join(segs), "".join(leg))
    elif kind == "line":
        W, H, P = 600, 220, 30
        lo, hi = min(0, min(vals)), max(vals) or 1
        xs = [P + (W - 2 * P) * i / max(len(vals) - 1, 1) for i in range(len(vals))]
        ys = [H - P - (H - 2 * P) * (v - lo) / ((hi - lo) or 1) for v in vals]
        path = " ".join("%s%.1f %.1f" % ("M" if i == 0 else "L", x, y) for i, (x, y) in enumerate(zip(xs, ys)))
        dots = "".join('<circle class="kxc-dot" cx="%.1f" cy="%.1f" r="4"><title>%s：%s%s</title></circle><text class="kxc-t" x="%.1f" y="%d" text-anchor="middle">%s</text>'
                       % (x, y, e(k), e(v), u, x, H - 8, e(k)) for (k, v), x, y in zip(pts, xs, ys))
        last = '<text class="kxc-tv" x="%.1f" y="%.1f" text-anchor="end">%s%s</text>' % (xs[-1], ys[-1] - 10, fmt(pts[-1][1]), u)
        body = ('<div class="kxc-line"><svg viewBox="0 0 %d %d" role="img" aria-label="%s"><line class="kxc-ax" x1="%d" y1="%d" x2="%d" y2="%d"/>'
                '<path class="kxc-path" pathLength="1" d="%s"/>%s%s</svg></div>' % (W, H, e(title), P, H - P, W - P, H - P, path, dots, last))
    else:
        mx = max(vals) or 1
        body = "".join('<div class="kxc-row" title="%s：%s%s"><span>%s</span><span class="kxc-track"><span class="kxc-fill" style="--w:%.1f%%"></span></span><span class="kxc-val">%s%s</span></div>'
                       % (e(k), e(v), u, e(k), 100 * f / mx, nv(v), u) for (k, v), f in zip(pts, vals))
    table = '<details><summary>数字を表で見る</summary><div class="tbl"><table><tr><th>項目</th><th>数値</th></tr>%s</table></div></details>' % "".join(
        "<tr><td>%s</td><td>%s%s</td></tr>" % (e(k), fmt(v), u) for k, v in pts)
    return ('<figure class="kxc"><div class="kxc-h"><strong>%s</strong><button type="button" class="kxc-re">もう一度</button></div>%s%s%s</figure>'
            % (e(title), body, ('<p class="kxc-note">%s</p>' % inline(note)) if note else "", table))

def fig_box(fn, cap, kind):
    """記事の中の作例画像・説明の図（assets/fig/ → docs/img/fig/）"""
    if not os.path.exists(os.path.join(ROOT, "assets", "fig", fn)):
        return ""  # 画像がまだ無い（あとで作る予定の）図は出さない
    label = {"ai": "AIで作成した作例", "draw": "説明用の図"}.get(kind, "")
    alt = (label + "：" if label else "") + cap
    tag = '<span class="fig-tag">%s</span>' % label if label else ""
    return ('<figure class="fig"><img src="../img/fig/%s" alt="%s" loading="lazy">'
            '<figcaption>%s%s</figcaption></figure>' % (html.escape(fn), html.escape(alt), tag, inline(cap)))

def md(text):
    out, lines, i = [], text.strip("\n").split("\n"), 0
    toc = []
    while i < len(lines):
        ln = lines[i].rstrip()
        m = re.match(r"\[\[(shop|travel):(.+?)\|(.+?)\]\]$", ln.strip())
        if not ln.strip():
            i += 1; continue
        mf = re.match(r"\[\[fig:([\w.\-]+)\|(.+?)(?:\|(ai|draw))?\]\]$", ln.strip())
        if mf:
            out.append(fig_box(mf.group(1), mf.group(2), mf.group(3) or "")); i += 1; continue
        mc = re.match(r"\[\[chart:(bar|col|counter|donut|line)\|(.+?)\|(.+?)(?:\|(.*?))?(?:\|(.*?))?\]\]$", ln.strip())
        if mc:
            out.append(chart_box(mc.group(1), mc.group(2), mc.group(3), mc.group(4) or "", mc.group(5) or "")); i += 1; continue
        if m:
            out.append((travel_box if m.group(1) == "travel" else shop_box)(m.group(2), m.group(3))); i += 1; continue
        if ln.startswith("## "):
            n = len(toc) + 1
            toc.append(ln[3:])
            out.append('<h2 id="s%d">%s</h2>' % (n, inline(ln[3:]))); i += 1; continue
        if ln.startswith("### "):
            out.append("<h3>%s</h3>" % inline(ln[4:])); i += 1; continue
        if ln.startswith("> "):
            buf = []
            while i < len(lines) and lines[i].startswith("> "):
                buf.append(inline(lines[i][2:])); i += 1
            out.append('<div class="note">%s</div>' % "<br>".join(buf)); continue
        if ln.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-+:?", c) for c in cells):
                    rows.append(cells)
                i += 1
            h = "<tr>" + "".join("<th>%s</th>" % inline(c) for c in rows[0]) + "</tr>"
            b = "".join("<tr>" + "".join("<td>%s</td>" % inline(c) for c in r) + "</tr>" for r in rows[1:])
            out.append('<div class="tbl"><table>%s%s</table></div>' % (h, b)); continue
        if re.match(r"(- |\d+\. )", ln):
            tag = "ol" if ln[0].isdigit() else "ul"
            items = []
            while i < len(lines) and re.match(r"(- |\d+\. )", lines[i]):
                items.append("<li>%s</li>" % inline(re.sub(r"^(- |\d+\. )", "", lines[i]))); i += 1
            out.append("<%s>%s</%s>" % (tag, "".join(items), tag)); continue
        buf = []
        while i < len(lines) and lines[i].strip() and not re.match(r"(#|- |\d+\. |\||> |\[\[)", lines[i]):
            buf.append(inline(lines[i].strip())); i += 1
        out.append("<p>%s</p>" % "<br>".join(buf))
    return "\n".join(out), toc

def load_articles():
    arts = []
    for fn in sorted(os.listdir(os.path.join(ROOT, "content"))):
        if not fn.endswith(".md"):
            continue
        raw = open(os.path.join(ROOT, "content", fn), encoding="utf-8").read()
        m = re.match(r"---\n(.*?)\n---\n(.*)", raw, re.S)
        meta = dict(l.split(":", 1) for l in m.group(1).split("\n") if ":" in l)
        meta = {k.strip(): v.strip() for k, v in meta.items()}
        d = fn[:10]
        slug = fn[11:-3]
        body, toc = md(m.group(2))
        arts.append(dict(meta, date=d, slug=slug, body=body, toc=toc, url="articles/%s.html" % slug))
    arts.sort(key=lambda a: a["date"], reverse=True)
    return arts

# ---------- レイアウト ----------
# 収益化できている個人ブログ（SWELL / AFFINGER 系）でよく使われる作りに寄せている:
# カテゴリのグローバルナビ、PCは2カラム（サイドバーに運営者・おすすめ商品・人気記事）、
# パンくず、記事タイトル直下の「プロモーション（広告）を含みます」表記（2026-10-29 通常の文字サイズに）、著者ボックス、シェアボタン、カテゴリ別一覧ページ、
# 構造化データ（Article / BreadcrumbList）。広告表記の全文はフッター。
CSS = """
:root{--bg:#fbfaf7;--fg:#1f2328;--muted:#5b636e;--line:#e6e2da;--card:#fff;--soft:#f3f1ec;--accent:ACCENT_L;--accent2:ACCENT2_L}
@media (prefers-color-scheme:dark){:root{--bg:#15161a;--fg:#e9e9ee;--muted:#a3a8b3;--line:#2c2f37;--card:#1d1f25;--soft:#23252c;--accent:ACCENT_D;--accent2:ACCENT2_D}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.9 "Hiragino Sans","Noto Sans JP",sans-serif}
img{max-width:100%}a{color:var(--accent)}
header{border-bottom:1px solid var(--line);background:var(--card)}
.wrap{max-width:1140px;margin:0 auto;padding:0 16px}
.top{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:14px 0 8px;flex-wrap:wrap}
.logo{font-weight:800;font-size:22px;text-decoration:none;color:var(--fg)}.logo span{color:var(--accent)}
.tagline{font-size:12px;color:var(--muted)}
.gnav{display:flex;gap:4px;overflow-x:auto;padding:4px 0 10px;scrollbar-width:none}.gnav::-webkit-scrollbar{display:none}
.gnav a{flex:0 0 auto;font-size:14px;font-weight:700;color:var(--fg);text-decoration:none;padding:6px 14px;border-radius:99px;background:var(--soft)}
.gnav a:hover,.gnav a.on{background:var(--accent);color:#fff}
.layout{display:grid;grid-template-columns:minmax(0,1fr) 300px;gap:40px;padding:24px 0 48px}
@media (max-width:900px){.layout{grid-template-columns:minmax(0,1fr);gap:8px}}
.hero{padding:20px 0 8px}.hero h1{font-size:28px;line-height:1.4;margin:0 0 10px}.hero p{color:var(--muted);margin:0;font-size:15px}
.hero-img{display:block;width:100%;height:auto;border-radius:14px}
.sec-h{font-size:20px;margin:40px 0 4px;padding-bottom:8px;border-bottom:3px solid var(--accent);display:flex;justify-content:space-between;align-items:baseline}
.sec-h a{font-size:13px;font-weight:400}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:16px;padding:16px 0}
.thumb{display:block;width:calc(100% + 32px);max-width:none;margin:-16px -16px 12px;aspect-ratio:1024/572;object-fit:cover;border-radius:12px 12px 0 0}
.card{overflow:hidden;background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px;text-decoration:none;color:var(--fg);display:block;transition:transform .15s}
.card:hover{border-color:var(--accent);transform:translateY(-2px)}.card h2,.card h3{font-size:16px;line-height:1.5;margin:6px 0}.card p{font-size:13px;color:var(--muted);margin:0}
.tag{display:inline-block;font-size:12px;padding:1px 10px;border-radius:99px;background:var(--accent);color:#fff;text-decoration:none}
.prtag{display:inline-block;font-size:11px;padding:0 8px;border:1px solid var(--muted);border-radius:4px;color:var(--muted);margin-left:8px;vertical-align:1px}
.date{font-size:12px;color:var(--muted);margin-left:8px}
.crumb{font-size:12px;color:var(--muted);margin-bottom:10px}.crumb a{color:var(--muted)}
article h1{font-size:26px;line-height:1.45;margin:10px 0}
article h2{font-size:21px;background:var(--soft);border-left:6px solid var(--accent);padding:10px 14px;border-radius:4px;margin-top:44px}
article h3{font-size:18px;margin-top:28px;border-bottom:2px solid var(--line);padding-bottom:4px}
.eyecatch{display:block;width:100%;height:auto;border-radius:12px;margin:8px 0 16px}
.lead{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px 16px;font-size:14px;margin:16px 0}
.lead strong{display:block;color:var(--accent)}
.gls{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px 20px;font-size:14px;margin:20px 0}.gls dl{margin:6px 0 0}.gls dt{font-weight:700;margin-top:8px}.gls dd{margin:0;color:var(--muted)}
.toc{background:var(--card);border:1px solid var(--line);border-top:4px solid var(--accent);border-radius:10px;padding:12px 20px;font-size:14px;margin:20px 0}
.fig{margin:22px 0;text-align:center}.fig img{max-width:100%;height:auto;border-radius:8px;border:1px solid rgba(127,127,127,.25)}.fig figcaption{font-size:.9em;color:var(--muted,#666);margin-top:8px;line-height:1.6}.fig-tag{display:inline-block;font-size:.78em;border:1px solid currentColor;border-radius:4px;padding:0 6px;margin-right:6px;vertical-align:1px}
.note{background:var(--card);border-left:4px solid var(--accent2);padding:10px 14px;border-radius:6px;margin:16px 0}
.tbl{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:14px}th,td{border:1px solid var(--line);padding:6px 10px;text-align:left}th{background:var(--soft)}
code{background:var(--card);border:1px solid var(--line);border-radius:4px;padding:0 4px;font-size:14px}
.shop{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px;margin:18px 0;display:flex;flex-wrap:wrap;gap:8px;align-items:center}
.shop-name{flex:1 1 100%;font-weight:700}
.btn{--bc:#888;display:inline-block;padding:7px 18px;border-radius:999px;background:#fff;color:color-mix(in srgb,var(--bc) 65%,#000);border:2px solid var(--bc);text-decoration:none;font-size:14px;font-weight:700;transition:background .15s}
.btn:hover{background:#fff8e6}.btn.amz{--bc:#ff9900;color:#b35c00}.btn.rkt{--bc:#bf0000;color:#bf0000}.btn.vc{--bc:#3fc1a5;color:#1a7f6a}
.picks{background:var(--card);border:2px solid var(--accent);border-radius:12px;padding:14px 16px;margin:24px 0}
.picks-h{font-weight:800;margin-bottom:6px}
.pick{display:flex;flex-wrap:wrap;align-items:center;gap:8px;padding:8px 0;border-top:1px solid var(--line)}
.pick div{flex:1 1 200px}.pick .adimg{flex:1 1 100%;text-align:center;margin:2px 0 6px;line-height:0}.adimg img{max-width:100%;height:auto;border-radius:8px}.adimg img[width="1"]{display:none}.pick span{display:block;font-size:13px;color:var(--muted)}
.adfacts{margin:6px 0;padding-left:1.2em;font-size:.9rem}.adfacts li{margin:2px 0}.pick .adnot,.pick .adchk{display:block;margin-top:4px}.pick .adchk{font-size:.75rem}
.rkimgs{display:flex!important;flex-wrap:wrap;gap:8px;align-items:flex-end;margin-top:8px}.rkimgs img{width:104px;height:104px;object-fit:contain;background:#fff;border-radius:8px;border:1px solid rgba(127,127,127,.3);display:block}.rkimgs small{flex:1 1 100%;font-size:11.5px;color:var(--muted);font-weight:400}.pick .ref,.shop .ref{display:block;font-size:12.5px;color:var(--muted);margin-top:3px;font-weight:400}.ref a{color:var(--accent)}
.share{display:flex;gap:8px;flex-wrap:wrap;margin:28px 0 8px}.share a{flex:1 1 90px;text-align:center;padding:8px;border-radius:8px;color:#fff;text-decoration:none;font-size:13px;font-weight:700}
.sx{background:#111}.sl{background:#06c755}.sh{background:#00a4de}
.author{display:flex;gap:14px;background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px;margin:24px 0;font-size:14px}
.avatar{flex:0 0 56px;height:56px;border-radius:50%;background:var(--accent);color:#fff;display:flex;align-items:center;justify-content:center;font-weight:800;font-size:22px}
.author p{margin:4px 0 0;color:var(--muted)}
.related{margin-top:24px}
.book .book-row{display:flex;gap:14px;align-items:flex-start;padding-top:8px}.book-cover{width:96px;flex:0 0 96px;border-radius:6px;box-shadow:0 2px 8px rgba(0,0,0,.2)}
.book-txt{flex:1 1 200px}.book-txt span{display:block;font-size:13px;color:var(--muted);margin:2px 0}.book-txt .book-note{font-size:12.5px}.book-txt .btn{margin-top:8px}
.next{background:var(--soft);border:2px dashed var(--accent2);border-radius:12px;padding:14px 18px;margin:32px 0 8px}
.next-h{font-weight:800;color:var(--accent)}.next p{margin:6px 0 0}
aside .box{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px;margin-bottom:20px;font-size:14px}
aside .box-h{font-weight:800;font-size:15px;margin:-4px 0 10px;padding-bottom:6px;border-bottom:2px solid var(--accent)}
aside .sticky{position:sticky;top:16px}
aside .picks{margin:0 0 20px}
.mini{display:flex;gap:10px;align-items:center;text-decoration:none;color:var(--fg);padding:8px 0;border-top:1px solid var(--line);line-height:1.5}
.mini:first-of-type{border-top:0}.mini img{flex:0 0 96px;width:96px;aspect-ratio:1024/572;object-fit:cover;border-radius:6px}
.mini b{display:inline-block;flex:0 0 22px;height:22px;border-radius:50%;background:var(--accent2);color:#fff;font-size:12px;text-align:center;line-height:22px}
.catlist a{display:flex;justify-content:space-between;text-decoration:none;color:var(--fg);padding:6px 0;border-top:1px solid var(--line)}.catlist a:first-of-type{border-top:0}
.catlist small{color:var(--muted)}
footer{border-top:1px solid var(--line);background:var(--card);padding:24px 0 40px;font-size:13px;color:var(--muted)}
footer a{color:var(--muted);margin-right:14px}.fcats{margin-bottom:10px;display:flex;flex-wrap:wrap;row-gap:6px}
html,body{overflow-x:clip}
.prnote{border-top:1px dashed var(--line);margin-top:14px;padding-top:12px}
.prline{margin:0 0 10px;color:var(--muted)}
.ainote{font-size:12.5px;color:var(--muted);margin:10px 0 0}
"""

for _k, _v in SITECFG["colors"].items():
    CSS = CSS.replace(_k, _v)
CSS += CHART_CSS + SITECFG.get("extra_css", "")
CSS = SITECFG.get("font_import", "") + CSS  # 2026-10-27 サイトごとの文字（Google Fonts の @import は先頭に置く）

GA_ID = (CFG.get("ga_measurement_id") or "").strip()
GA = ("""<script async src="https://www.googletagmanager.com/gtag/js?id=%s"></script>
<script>window.dataLayer=window.dataLayer||[];function gtag(){dataLayer.push(arguments);}gtag('js',new Date());gtag('config','%s');</script>""" % (GA_ID, GA_ID)) if GA_ID else ""

PR_TEXT = "※本サイトはプロモーション（広告）を含みます。商品リンクから購入されると運営者に紹介料が入ることがあります。"
CATS = []          # build() で埋める: [(カテゴリ名, 記事数)]
SIDEBAR = ""       # build() で埋める（各ページ共通）

def cat_slug(c):
    return (SITECFG.get("category_slugs") or {}).get(c) or "c" + hashlib.md5(c.encode()).hexdigest()[:6]

def page(title, desc, body, path, depth=0, og_image="og.png", ld="", cat_on="", sidebar=True, side_picks=None):
    up = "../" * depth
    e = html.escape
    full = title if title == NAME else "%s｜%s" % (title, NAME)
    gnav = '<a href="%sindex.html"%s>ホーム</a>' % (up, ' class="on"' if path == "index.html" else "") + "".join(
        '<a href="%scategory/%s.html"%s>%s</a>' % (up, cat_slug(c), ' class="on"' if c == cat_on else "", e(c)) for c, _ in CATS)
    # 記事ページの右側の定番アイテムは、その記事（無ければカテゴリ）の商品に差し替える（2026-11-23 本人指示）
    side = SIDEBAR.replace(SIDE_PICKS, side_picks) if side_picks else SIDEBAR
    main = ('<div class="layout"><main>%s</main><aside>%s</aside></div>' % (body, side.replace("UP/", up))) if sidebar \
        else '<div class="layout" style="grid-template-columns:minmax(0,1fr)"><main>%s</main></div>' % body
    html_out = """<!doctype html><html lang="ja"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>%s</title><meta name="description" content="%s">
<link rel="canonical" href="%s"><meta property="og:title" content="%s"><meta property="og:description" content="%s">
<meta property="og:type" content="website"><meta property="og:url" content="%s"><meta property="og:image" content="%sOGIMG">
<meta name="twitter:card" content="summary_large_image">
<style>%s</style>%s%s</head><body>
<header><div class="wrap"><div class="top"><a class="logo" href="%sindex.html">LOGO_HTML</a><span class="tagline">%s</span></div>
<nav class="gnav">%s</nav></div></header>
<div class="wrap">%s</div>
<footer><div class="wrap"><div class="fcats">%s</div><a href="%sabout.html">このサイトについて</a><a href="%sprivacy.html">プライバシーポリシー</a>%s
<div class="prnote">%s</div><div>© %d %s</div></div></footer></body></html>""" % (
        e(full), e(desc), SITE + path, e(full), e(desc), SITE + path, SITE, CSS, GA, ld,
        up, e(SITECFG.get("og", {}).get("sub", "")), gnav, main,
        "".join('<a href="%scategory/%s.html">%s</a>' % (up, cat_slug(c), e(c)) for c, _ in CATS),
        up, up,
        ('<a href="%s" target="_blank" rel="noopener">お問い合わせ</a>' % e(CFG["contact_url"])) if CFG.get("contact_url") else "",
        PR_TEXT, date.today().year, NAME)
    return html_out.replace("OGIMG", og_image)

def card(a, up="", h="h2"):
    e = html.escape
    thumb = ('<img class="thumb" loading="lazy" src="%simg/articles/%s.jpg" alt="">' % (up, a["slug"])) if IMAGES else ""
    return ('<a class="card" href="%s%s">%s<span class="tag">%s</span><span class="date">%s</span>'
            '<%s>%s</%s><p>%s</p></a>' % (up, a["url"], thumb, e(a.get("category", "")), a["date"], h, e(a["title"]), h, e(a["description"])))

def mini(a, n=0):
    e = html.escape
    img = ('<img loading="lazy" src="UP/img/articles/%s.jpg" alt="">' % a["slug"]) if IMAGES else ("<b>%d</b>" % n if n else "")
    return '<a class="mini" href="UP/%s">%s<span>%s</span></a>' % (a["url"], img, e(a["title"]))

def profile_html():
    if SITECFG.get("profile_html"):
        return SITECFG["profile_html"]
    m = re.findall(r"<p>(.*?)</p>", SITECFG["about_html"], re.S)
    return m[1] if len(m) > 1 else (m[0] if m else "")

def author_box(up):
    name = SITECFG.get("profile_name", "運営者")
    return ('<div class="author"><div class="avatar">%s</div><div><strong>この記事を書いた人：%s</strong><p>%s</p>'
            '<p><a href="%sabout.html">運営者について詳しく</a></p></div></div>' % (html.escape(name[:1]), html.escape(name), profile_html(), up))

def next_step_box():
    """まとめの後に出す「次の一歩」（『人を動かす』の発信への応用: 小さな一歩・問いかけ・感謝）"""
    s = SITECFG.get("next_step_html")
    return ('<div class="next"><div class="next-h">今日できる次の一歩</div>%s</div>' % s) if s else ""

def share(url, title):
    q = urllib.parse.quote
    return ('<div class="share"><a class="sx" rel="noopener" target="_blank" href="https://twitter.com/intent/tweet?url=%s&text=%s">Xでシェア</a>'
            '<a class="sl" rel="noopener" target="_blank" href="https://social-plugins.line.me/lineit/share?url=%s">LINEで送る</a>'
            '<a class="sh" rel="noopener" target="_blank" href="https://b.hatena.ne.jp/entry/panel/?url=%s">はてブ</a></div>'
            % (q(url, safe=""), q(title), q(url, safe=""), q(url, safe="")))

def jsonld(obj):
    return '<script type="application/ld+json">%s</script>' % json.dumps(obj, ensure_ascii=False)

def crumbs(items):
    """items: [(名前, 相対URL or None)]"""
    e = html.escape
    vis = " ＞ ".join(('<a href="%s">%s</a>' % (u, e(n))) if u else e(n) for n, u in items)
    return '<div class="crumb">%s</div>' % vis

def crumbs_ld(items):
    return jsonld({"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": n, "item": SITE + u} for i, (n, u) in enumerate(items)]})

def write(path, s):
    p = os.path.join(OUT, path)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "w", encoding="utf-8").write(s.replace("LOGO_HTML", SITECFG["logo_html"]))

# 2026-12-15 本人指示「文章の合間に挿絵付けて」。assets/articles/sec_map.json {"<slug>--s<N>": 見出しの文} にある画像を、その見出しの最初の段落のあとに入れる（幅960に縮小して img/sec/ へ）。画像が無ければ何もしない
def sec_images(a, art):
    mp = os.path.join(ROOT, "assets", "articles", "sec_map.json")
    if not (IMAGES and os.path.exists(mp)):
        return art
    from PIL import Image
    for key, head in json.load(open(mp, encoding="utf-8")).items():
        src = os.path.join(ROOT, "assets", "articles", key + ".jpg")
        if key.rsplit("--s", 1)[0] != a["slug"] or head not in a["toc"] or not os.path.exists(src):
            continue
        dst = os.path.join(OUT, "img", "sec", key + ".jpg")
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if not os.path.exists(dst) or os.path.getmtime(dst) < os.path.getmtime(src):
            im = Image.open(src).convert("RGB")
            im.thumbnail((960, 960))
            im.save(dst, "JPEG", quality=82, optimize=True)
        w, h = Image.open(dst).size
        alt = "AIで作成したイメージ画像：" + re.sub(r"<[^>]+>", "", inline(head))
        fig = '<figure class="sec-img" style="margin:20px 0"><img loading="lazy" decoding="async" style="width:100%%;height:auto;border-radius:10px;display:block" src="../img/sec/%s.jpg" alt="%s" width="%d" height="%d"></figure>' % (key, html.escape(alt), w, h)
        m = re.search(r'<h2 id="s%d">.*?</h2>' % (a["toc"].index(head) + 1), art, re.S)
        if not m:
            continue
        nx = art.find("<h2", m.end()); nx = len(art) if nx < 0 else nx
        p = re.match(r"\s*<p>.*?</p>", art[m.end():nx], re.S)
        k = m.end() + (p.end() if p else 0)
        art = art[:k] + fig + art[k:]
    return art

def build():
    global CATS, SIDEBAR
    e = html.escape
    arts = load_articles()
    for d in ("articles", "category"):
        if os.path.isdir(os.path.join(OUT, d)):
            shutil.rmtree(os.path.join(OUT, d))
    fig_src = os.path.join(ROOT, "assets", "fig")
    if os.path.isdir(fig_src):
        fig_out = os.path.join(OUT, "img", "fig")
        if os.path.isdir(fig_out):
            shutil.rmtree(fig_out)
        shutil.copytree(fig_src, fig_out)
    if IMAGES:
        import make_images
        make_images.generate(arts, SITECFG, OUT)
    order = []
    for a in arts:
        if a.get("category") and a["category"] not in order:
            order.append(a["category"])
    pref = list(SITECFG.get("picks", {}).keys())
    order.sort(key=lambda c: pref.index(c) if c in pref else len(pref))
    CATS = [(c, sum(1 for a in arts if a.get("category") == c)) for c in order]
    by_slug = {a["slug"]: a for a in arts}
    featured = [by_slug[s] for s in SITECFG.get("featured", []) if s in by_slug] or arts[:5]

    # サイドバー（UP/ はページの深さに合わせて置き換える）
    SIDEBAR = ('<div class="box"><div class="box-h">運営者</div>%s<p style="margin:8px 0 0"><a href="UP/about.html">プロフィールを見る</a></p></div>'
               % profile_html()) + \
        '<div class="box"><div class="box-h">はじめての方におすすめ</div>%s</div>' % "".join(mini(a, n + 1) for n, a in enumerate(featured)) + \
        '<div class="box catlist"><div class="box-h">カテゴリ</div>%s</div>' % "".join(
            '<a href="UP/category/%s.html">%s<small>%d記事</small></a>' % (cat_slug(c), e(c), n) for c, n in CATS) + \
        '<div class="sticky">%s</div>' % picks_box("", SITECFG["home_picks_title"])
    global SIDE_PICKS
    SIDE_PICKS = '<div class="sticky">%s</div>' % picks_box("", SITECFG["home_picks_title"])

    # トップページ
    hero = '<div class="hero"><h1>%s</h1><p>%s</p></div>' % (SITECFG["hero_title"], SITECFG["hero_text"])
    if SITECFG.get("hero_html"):
        hero = SITECFG["hero_html"].replace("{N_ARTICLES}", str(len(arts))).replace("{N_CATS}", str(len(CATS)))
    if IMAGES:
        hero = '<img class="hero-img" src="img/header.jpg" alt="%s">' % e(("AIで作成したイメージ画像：" + NAME) if SITECFG.get("header_ai", True) else NAME) + hero
    home = hero + '<h2 class="sec-h">はじめての方へ：まず読みたい記事</h2><div class="cards">%s</div>' % "".join(card(a, "", "h3") for a in featured)
    home += picks_box("", SITECFG["home_picks_title"])
    home += '<h2 class="sec-h">新着記事</h2><div class="cards">%s</div>' % "".join(card(a, "", "h3") for a in arts[:6])
    for c, n in CATS:
        items = [a for a in arts if a.get("category") == c]
        home += ('<h2 class="sec-h">%s<a href="category/%s.html">%sの記事をすべて見る（%d）</a></h2><div class="cards">%s</div>'
                 % (e(c), cat_slug(c), e(c), n, "".join(card(a, "", "h3") for a in items[:3])))
    home_ld = jsonld({"@context": "https://schema.org", "@type": "WebSite", "name": NAME, "url": SITE})
    write("index.html", page(SITECFG.get("home_title") or NAME, SITECFG["home_description"], home, "index.html", ld=home_ld))

    # カテゴリページ
    for c, n in CATS:
        items = [a for a in arts if a.get("category") == c]
        url = "category/%s.html" % cat_slug(c)
        head = '<h1 class="sec-h" style="margin-top:0">%s の記事一覧（%d件）</h1>' % (e(c), n)
        if SITECFG.get("category_head_html"):  # 2026-10-27 カテゴリページの見出しをサイトごとに
            no = [x for x, _ in CATS].index(c) + 1
            others = "".join('<a href="%s.html">%s<small>%d</small></a>' % (cat_slug(x), e(x), k) for x, k in CATS if x != c)
            head = SITECFG["category_head_html"]
            for k, v in (("{CAT}", e(c)), ("{N}", str(n)), ("{NO}", "%02d" % no), ("{N_CATS}", str(len(CATS))), ("{N_ALL}", str(len(arts))),
                         ("{NEW}", items[0]["date"]), ("{INTRO}", (SITECFG.get("category_intros") or {}).get(c, "")), ("{OTHERS}", others)):
                head = head.replace(k, v)
        body = (crumbs([("ホーム", "../index.html"), (c, None)]) + '<div class="cx-page">' + head +
                '<div class="cards">%s</div>' % "".join(card(a, "../") for a in items) + '</div>' +
                picks_box(c, SITECFG["picks_title_long"]) + SITECFG.get("category_js", ""))
        # 2026-12-08 カテゴリページの題・説明文をサイトごとに（site-improve-daily）。category_titles が無いサイトは今まで通り
        ctitle = (SITECFG.get("category_titles") or {}).get(c)
        ctitle = ("%s｜%d本の記事" % (ctitle, n)) if ctitle else "%sの記事一覧" % c
        cdesc = (SITECFG.get("category_titles") and (SITECFG.get("category_intros") or {}).get(c)) or "%s「%s」カテゴリの記事一覧。" % (NAME, c)
        write(url, page(ctitle, cdesc, body, url, 1,
                        ld=crumbs_ld([("ホーム", "index.html"), (c, url)]), cat_on=c))

    # 記事ページ
    for a in arts:
        toc = ('<div class="toc"><strong>目次</strong><ol>%s</ol></div>' %
               "".join('<li><a href="#s%d">%s</a></li>' % (n + 1, inline(t)) for n, t in enumerate(a["toc"]))) if a["toc"] else ""
        others = [o for o in arts if o is not a and o.get("category") == a.get("category")][:4]
        others += [o for o in arts if o is not a and o not in others][:4 - len(others)]
        rel = '<div class="related"><h2 class="sec-h">あわせて読みたい</h2><div class="cards">%s</div></div>' % "".join(card(o, "../", "h3") for o in others)
        cat = a.get("category", "")
        art = a["body"]
        # 導入文のあと（最初の見出しの前）に目次と短い誘導、まとめの前に全部入りの誘導
        # むずかしい言葉の一言説明（2026-12-18 本人指示「初心者にわかりやすく」）。glossary.json にあり、この記事に出てくる言葉だけ並べる
        gl = [(t, d) for t, d in GLOSSARY.items() if t in art]
        if gl:
            toc += ('<div class="gls"><strong>この記事に出てくる言葉</strong><dl>%s</dl></div>'
                    % "".join("<dt>%s</dt><dd>%s</dd>" % (html.escape(t), html.escape(d)) for t, d in gl))
        k = art.find("<h2")
        if k > 0:
            art = art[:k] + toc + picks_box(cat, SITECFG["picks_title_short"], compact=True, slug=a["slug"]) + art[k:]
        else:
            art = toc + art
        k = art.rfind('<h2 id="s%d">' % len(a["toc"])) if a["toc"] else -1
        if k > 0:
            art = art[:k] + picks_box(cat, SITECFG["picks_title_long"], slug=a["slug"]) + vc_box(cat, a["slug"]) + book_box() + art[k:]
        else:
            art += picks_box(cat, SITECFG["picks_title_long"], slug=a["slug"]) + vc_box(cat, a["slug"]) + book_box()
        art = sec_images(a, art)
        cu = "category/%s.html" % cat_slug(cat)
        body = ('%s<article><a class="tag" href="../%s">%s</a><span class="date">%s</span><h1>%s</h1><p class="prline">%s</p>%s'
                '<div class="lead"><strong>この記事でわかること</strong>%s</div>%s</article>%s%s%s'
                % (crumbs([("ホーム", "../index.html"), (cat, "../" + cu), (a["title"], None)]),
                   cu, e(cat), a["date"], e(a["title"]), PR_LINE,
                   ('<img class="eyecatch" src="../img/articles/%s.jpg" alt="%s">' % (a["slug"], e(eyecatch_alt(a)))) if IMAGES else "",
                   e(a["description"]), art + next_step_box() + '<p class="ainote">%s%s</p>' % (AI_NOTE, AI_NOTE_IMG if eyecatch_is_ai(a["slug"]) else "") + (CHART_JS if 'class="kxc"' in art else "") + SITECFG.get("article_js", ""), share(SITE + a["url"], a["title"]), author_box("../"), rel))
        ld = jsonld({"@context": "https://schema.org", "@type": "Article", "headline": a["title"], "description": a["description"],
                     "datePublished": a["date"], "image": SITE + (("img/articles/%s.jpg" % a["slug"]) if IMAGES else "og.png"),
                     "author": {"@type": "Person", "name": SITECFG.get("profile_name", "運営者"), "url": SITE + "about.html"},
                     "publisher": {"@type": "Organization", "name": NAME}, "mainEntityOfPage": SITE + a["url"]}) + \
            crumbs_ld([("ホーム", "index.html"), (cat, cu), (a["title"], a["url"])])
        write(a["url"], page(a["title"], a["description"], body, a["url"], 1,
                             ("img/articles/%s.jpg" % a["slug"]) if IMAGES else "og.png", ld=ld, cat_on=cat,
                             side_picks='<div class="sticky">%s</div>' % picks_box(cat, SITECFG["home_picks_title"], slug=a["slug"])))
    about = ('<article><h1>このサイトについて</h1>' + SITECFG["about_html"] +
             '<h2>広告について</h2><p>当サイトは Amazonアソシエイト・楽天アフィリエイトに参加しており、紹介した商品の購入により運営者が紹介料を受け取ることがあります。Amazonのアソシエイトとして、当サイトは適格販売により収入を得ています。</p>'
             + SITECFG.get("ads_extra_html", "") + '</article>')
    write("about.html", page("このサイトについて", NAME + "の運営方針と広告について。", about, "about.html"))
    privacy = """<article><h1>プライバシーポリシー</h1>
<h2>アクセス解析</h2><p>当サイトは Google アナリティクスを利用しています。Cookie を使ってアクセス情報を収集しますが、個人を特定する情報は含みません。Cookie はブラウザの設定で無効にできます。</p>
<h2>広告</h2><p>当サイトは Amazonアソシエイト・楽天アフィリエイト%sを利用しています。これらのサービスは Cookie を使用することがあります。</p>
<h2>免責事項</h2><p>掲載内容の正確性には注意していますが、内容を保証するものではありません。当サイトの情報によって生じた損害について責任を負いかねます。</p></article>""" % SITECFG.get("asp_names", "")
    write("privacy.html", page("プライバシーポリシー", NAME + "のプライバシーポリシーと免責事項。", privacy, "privacy.html", sidebar=False))
    urls = ["index.html", "about.html", "privacy.html"] + ["category/%s.html" % cat_slug(c) for c, _ in CATS] + [a["url"] for a in arts]
    write("sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' +
          "".join("<url><loc>%s%s</loc></url>\n" % (SITE, u) for u in urls) + "</urlset>\n")
    write("robots.txt", "User-agent: *\nAllow: /\nSitemap: %ssitemap.xml\n" % SITE)
    write(".nojekyll", "")
    print("built %d articles, %d categories" % (len(arts), len(CATS)))


# ---------- スクロールで現れる動き（2026-11-05 本人指示「今季アニメみたいなアニメーションを他のページ・他のサイトにも。同じに見えないように」） ----------
# サイトごとに動きの種類（FX_VARIANT）を変えている。書き出した全 HTML の </body> の前に 1 回だけ入れる。
# 動きを減らす設定の人・JS が動かない環境では何も隠さない。
FX_CSS = {
 "rise":   ".fx{opacity:0;transform:translateY(26px);filter:blur(4px)}.fx.fx-in{opacity:1;transform:none;filter:none;transition:opacity .7s ease,transform .8s cubic-bezier(.2,.8,.2,1),filter .7s ease}",
 "neon":   ".fx{opacity:0;transform:scale(.94)}.fx.fx-in{opacity:1;transform:none;transition:opacity .45s ease,transform .5s cubic-bezier(.3,1.4,.5,1);animation:fxglow 1.2s ease .1s}@keyframes fxglow{0%,100%{box-shadow:none}35%{box-shadow:0 0 0 2px var(--accent,#c4f),0 0 22px var(--accent,#c4f)}}",
 "stamp":  ".fx{opacity:0;transform:rotate(-3deg) scale(1.08)}.fx.fx-in{opacity:1;transform:none;transition:opacity .35s ease,transform .55s cubic-bezier(.3,1.6,.5,1)}",
 "slideL": ".fx{opacity:0;transform:translateX(-38px)}.fx.fx-in{opacity:1;transform:none;transition:opacity .6s ease,transform .7s cubic-bezier(.2,.8,.2,1)}",
 "slideR": ".fx{opacity:0;transform:translateX(30px)}.fx.fx-in{opacity:1;transform:none;transition:opacity .5s ease,transform .6s cubic-bezier(.2,.8,.2,1)}",
 "wipe":   ".fx{clip-path:inset(0 100% 0 0)}.fx.fx-in{clip-path:inset(0 0 0 0);transition:clip-path .8s cubic-bezier(.65,0,.35,1)}",
 "zoom":   ".fx{opacity:0;transform:scale(.88)}.fx.fx-in{opacity:1;transform:none;transition:opacity .5s ease,transform .6s cubic-bezier(.2,.9,.3,1.2)}",
 "paper":  ".fx{opacity:0;transform:translateY(-32px) rotate(2.5deg)}.fx.fx-in{opacity:1;transform:none;transition:opacity .4s ease,transform .75s cubic-bezier(.34,1.56,.64,1)}",
 "calm":   ".fx{opacity:0;transform:translateY(12px)}.fx.fx-in{opacity:1;transform:none;transition:opacity 1s ease,transform 1s ease}",
 "heart":  ".fx{opacity:0;transform:scale(.78)}.fx.fx-in{opacity:1;transform:none;transition:opacity .4s ease,transform .6s cubic-bezier(.3,1.8,.5,1)}",
 "skew":   ".fx{opacity:0;transform:translateY(34px) skewY(4deg)}.fx.fx-in{opacity:1;transform:none;transition:opacity .4s ease,transform .5s cubic-bezier(.2,.9,.2,1)}",
 "mist":   ".fx{opacity:0;filter:blur(10px)}.fx.fx-in{opacity:1;filter:none;transition:opacity 1.1s ease,filter 1.2s ease}",
 "curtain":".fx{clip-path:inset(0 50% 0 50%);opacity:.2}.fx.fx-in{clip-path:inset(0 0 0 0);opacity:1;transition:clip-path .75s cubic-bezier(.7,0,.3,1),opacity .5s ease}",
 "ink":    ".fx{opacity:0;filter:blur(3px) saturate(0)}.fx.fx-in{opacity:1;filter:none;transition:opacity 1.3s ease,filter 1.6s ease}",
 "bloom":  ".fx{opacity:0;transform:scale(1.06) rotate(-1deg);filter:blur(3px)}.fx.fx-in{opacity:1;transform:none;filter:none;transition:opacity .8s ease,transform .9s ease,filter .9s ease}",
}
def fx_snippet(variant, sel, step=70):
    return ('<style id="fx-css">@media (prefers-reduced-motion:no-preference){%s}</style>'
            '<script id="fx-js">(function(){if(matchMedia("(prefers-reduced-motion: reduce)").matches)return;'
            'var L=[].slice.call(document.querySelectorAll(%s));if(!L.length)return;L.forEach(function(el){el.classList.add("fx")});'
            # 2026-11-05: IntersectionObserver の合図が届かず透明のまま残る環境があったため、位置を直接見て出す
            'function chk(){var h=window.innerHeight||document.documentElement.clientHeight;if(!h)return;var n=0;'
            'L=L.filter(function(t){if(t.getBoundingClientRect().top<h*.94){t.style.transitionDelay=Math.min(n++,6)*%d+"ms";t.classList.add("fx-in");'
            'setTimeout(function(){t.style.transitionDelay=""},1600);return false}return true});'
            'if(!L.length){removeEventListener("scroll",chk);removeEventListener("resize",chk)}}'
            'addEventListener("scroll",chk,{passive:true});addEventListener("resize",chk);addEventListener("load",chk);setTimeout(chk,60);setTimeout(chk,800)})()</script>') % (FX_CSS[variant], json.dumps(sel), step)
def fx_inject(out_dir, variant, sel):
    """書き出した HTML 全部に動きを入れる（もう入っていれば入れ直す）"""
    snip = fx_snippet(variant, sel); n = 0
    for root, _, files in os.walk(out_dir):
        for f in files:
            if not f.endswith(".html"): continue
            p = os.path.join(root, f); s = open(p, encoding="utf-8").read()
            if "</body>" not in s or 'http-equiv="refresh"' in s: continue
            s = re.sub(r'<style id="fx-css">.*?</script>', "", s, flags=re.S)
            s = s.replace("</body>", snip + "</body>", 1)
            open(p, "w", encoding="utf-8").write(s); n += 1
    print("fx:", variant, n, "pages")


if __name__ == "__main__":
    build()
    fx_inject(OUT, 'stamp', 'main .card, main h2, main .eyecatch, main .tbl, main .picks, main .shop, main .toc, main .lead, main .author, main .next, main .note, main blockquote, aside .box')
