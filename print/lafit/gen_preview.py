#!/usr/bin/env python3
"""Generate preview/index.html (comparison page) from faces.json + faces.css."""
import json, pathlib
ROOT = pathlib.Path(__file__).parent
F = json.loads((ROOT / "preview/faces.json").read_text())
CSS = (ROOT / "faces.css").read_text()

def mock(key, kind):
    return f'<figure class="mock m-{kind}"><div class="frame">{F[key]}<div class="guide trim"></div><div class="guide safez"></div></div><figcaption>{"Лицо" if key.endswith("front") else "Оборот"}</figcaption></figure>'

V = [
 ("cards", "card-a", "card", "A. Ночь", True,
  "Тёмное лицо с тем же шрифтовым логотипом, что на сайте, светлый оборот со всеми контактами и QR на lafit.studio.",
  "Совпадает с сайтом один в один: визитка, QR и сайт выглядят как одно целое. В пачке белых визиток тёмная заметна сразу. Фотографий нет, поэтому печать дешёвая и предсказуемая.",
  "Тёмная заливка требует нормальной типографии: на дешёвом цифровом станке возможны полосы. Попросите пробный оттиск.",
  "400 г/м², матовая ламинация с двух сторон. Опция: белое или серебряное тиснение логотипа на лице."),
 ("cards", "card-b", "card", "B. Светлая", False,
  "Тот же логотип сайта, но в светлой версии: тёмно-фиолетовый на лиловом. Оборот тёмный, с местом под имя тренера и QR на онлайн-запись.",
  "Подходит, если нужны персональные визитки тренеров: один шаблон, меняется только строка с именем. Светлое лицо легче печатать ровно, чем сплошную тёмную заливку.",
  "Розовые поля в квадратных скобках это заглушки, их нужно заполнить или убрать. Лиловый фон бледный, на некоторых станках может уйти в серый, нужен пробный оттиск.",
  "350–400 г/м², soft-touch ламинация."),
 ("cards", "card-c", "card", "C. Шёлк", False,
  "Фото зала с гамаками на всё лицо и надпись LA·FIT в стиле настенного логотипа студии.",
  "Самая эмоциональная: сразу видно, чем студия отличается от обычного фитнеса. Связывает визитку с тем, что человек увидит на стене в зале.",
  "На 85 мм фото читается скорее как фактура. Настенный LA·FIT отличается от шрифтового логотипа сайта, это два разных фирменных стиля.",
  "400 г/м², глянцевая или soft-touch ламинация, чтобы фото было насыщенным."),
 ("flyers", "flyer-1", "a5", "1. A5, расписание (EN)", True,
  "Лицо: фото зала, предложение и цены. Оборот: недельное расписание, все цены, два QR (онлайн-запись и WhatsApp) и контакты.",
  "Отвечает на все вопросы нового клиента на одном листе: что, когда, сколько стоит и как записаться. Такую листовку оставляют на холодильнике, а не выбрасывают.",
  "Расписание меняется, поэтому печатайте малыми тиражами (100–200) и обязательно заполните дату «valid from». QR на лицевой стороне ведёт на актуальное расписание.",
  "A5 148×210 мм, 170 г/м² матовая мелованная, двусторонняя 4+4."),
 ("flyers", "flyer-2", "a5", "2. A5, детский черлидинг (RU)", False,
  "Отдельная листовка для родителей: группы по возрасту, дни, цена пробного занятия и QR сразу в WhatsApp.",
  "Детские абонементы самые длинные по сроку, а решают родители. Текст на русском, потому что занятия ведутся на русском и украинском. Подходит для школ, детских садов и русско-украинских сообществ.",
  "Узкая аудитория. Если нужна украинская версия, это замена текста, макет тот же.",
  "A5, 170 г/м² матовая, 4+4. Можно печатать односторонней, если оборот перенести на сайт."),
 ("flyers", "flyer-3", "dl", "3. DL, евробуклет для стоек (EN)", False,
  "Узкая карточка 99×210 мм про воздушную йогу: для стоек в отелях, кафе и у консьержей.",
  "DL помещается в стандартные стойки и конверты. Акцент на воздушной йоге, самом заметном направлении студии для туристов и новых жителей.",
  "Работает только если есть договорённости с местами размещения. Без них это деньги на ветер.",
  "DL 99×210 мм, 250–300 г/м² (жёсткая, чтобы стояла в стойке), 4+4."),
]

def section(cat):
    out = []
    for c, k, kind, title, rec, what, why, risk, paper in V:
        if c != cat: continue
        badge = '<span class="rec">Рекомендую</span>' if rec else ''
        out.append(f'''<article class="variant{' is-rec' if rec else ''}">
  <header><h3>{title}</h3>{badge}</header>
  <div class="pair">{mock(k+"-front", kind)}{mock(k+"-back", kind)}</div>
  <div class="notes"><p class="what">{what}</p>
  <dl><div><dt>Почему</dt><dd>{why}</dd></div><div><dt>Риски</dt><dd>{risk}</dd></div><div><dt>Печать</dt><dd>{paper}</dd></div></dl></div>
</article>''')
    return "\n".join(out)

page = f'''<title>LA Fit print kit</title>
<meta name="claude:viewport-fit-sides" content="cover">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Cormorant+Garamond:ital,wght@0,300;0,400;0,500;1,300;1,400&family=Inter:wght@300;400;500&family=Jost:wght@500;600&display=swap">
<style>
{CSS}
/* Page chrome: a print-shop proofing table. Mockups keep their own print colors. */
:root {{ --bg:#efeaf3; --panel:#ffffff; --ink:#1a0d2e; --sub:#5f5670; --line:#ddd3e6; --acc:#5b2d8e; --cut:#e0457b; --safec:#1c9bb8; }}
@media (prefers-color-scheme: dark) {{ :root:not([data-theme="light"]) {{ --bg:#140b22; --panel:#1f1433; --ink:#f2edf8; --sub:#b3a8c4; --line:#33264a; --acc:#c49de0; color-scheme: dark; }} }}
:root[data-theme="dark"] {{ --bg:#140b22; --panel:#1f1433; --ink:#f2edf8; --sub:#b3a8c4; --line:#33264a; --acc:#c49de0; color-scheme: dark; }}
body {{ background: var(--bg); color: var(--ink); font-family: 'Inter', system-ui, sans-serif; font-size: 15px; line-height: 1.55; }}
.wrap {{ max-width: 1240px; margin: 0 auto; padding-left: max(16px, env(safe-area-inset-left, 0px)); padding-right: max(16px, env(safe-area-inset-right, 0px)); padding-block: 40px 64px; }}
h1.t {{ font-family: 'Cormorant Garamond', Georgia, serif; font-weight: 400; font-size: clamp(34px, 5vw, 52px); line-height: 1.05; text-wrap: balance; }}
.intro {{ max-width: 68ch; color: var(--sub); margin-top: 12px; }}
.specs {{ display: flex; flex-wrap: wrap; gap: 8px 22px; margin-top: 20px; font-size: 13px; color: var(--sub); }}
.specs b {{ color: var(--ink); font-weight: 500; }}
.toolbar {{ position: sticky; top: env(safe-area-inset-top, 0px); z-index: 5; background: var(--bg); padding-block: 12px; margin-top: 18px; border-bottom: 1px solid var(--line); display: flex; flex-wrap: wrap; gap: 10px 18px; align-items: center; font-size: 13px; }}
body::before {{ content: ""; position: fixed; inset: 0 0 auto; height: env(safe-area-inset-top, 0px); z-index: 10; background: var(--bg); }}
.toolbar label {{ display: inline-flex; gap: 8px; align-items: center; cursor: pointer; }}
.toolbar .lg {{ color: var(--sub); display: inline-flex; gap: 14px; }}
.toolbar .lg i {{ display: inline-block; width: 18px; border-top: 2px dashed var(--cut); vertical-align: middle; margin-right: 6px; }}
.toolbar .lg i.s {{ border-color: var(--safec); }}
.toolbar a {{ color: var(--acc); }}
h2.sec {{ font-family: 'Cormorant Garamond', Georgia, serif; font-weight: 400; font-size: 34px; margin-top: 44px; display: flex; gap: 14px; align-items: baseline; flex-wrap: wrap; }}
h2.sec small {{ font-family: 'Inter', sans-serif; font-size: 13px; color: var(--sub); }}
.variant {{ background: var(--panel); border: 1px solid var(--line); padding: 22px; margin-top: 18px; display: grid; gap: 18px; }}
.variant.is-rec {{ border-color: var(--acc); box-shadow: 0 0 0 1px var(--acc); }}
.variant header {{ display: flex; gap: 12px; align-items: center; flex-wrap: wrap; }}
.variant h3 {{ font-size: 18px; font-weight: 500; }}
.rec {{ font-size: 11px; letter-spacing: .14em; text-transform: uppercase; background: var(--acc); color: var(--panel); padding: 4px 10px; }}
.pair {{ display: flex; flex-wrap: wrap; gap: 22px; align-items: flex-start; }}
.mock {{ margin: 0; min-width: 0; max-width: 100%; }}
.mock figcaption {{ font-size: 12px; color: var(--sub); margin-top: 8px; letter-spacing: .06em; }}
.frame {{ position: relative; overflow: hidden; box-shadow: 0 1px 2px rgba(26,13,46,.18), 0 10px 28px rgba(26,13,46,.16); }}
.m-card .frame {{ zoom: 1.32; width: 85mm; height: 55mm; }}
.m-a5 .frame {{ zoom: .82; width: 148mm; height: 210mm; }}
.m-dl .frame {{ zoom: .82; width: 99mm; height: 210mm; }}
.frame > .face {{ margin: -3mm; }}
.guide {{ display: none; position: absolute; pointer-events: none; border: .3mm dashed var(--cut); }}
.guide.trim {{ inset: 3mm; }} .guide.safez {{ inset: 7mm; border-color: var(--safec); }}
.m-a5 .guide.safez, .m-dl .guide.safez {{ inset: 8mm; }}
body.bleed .m-card .frame {{ width: 91mm; height: 61mm; }}
body.bleed .m-a5 .frame {{ width: 154mm; height: 216mm; }}
body.bleed .m-dl .frame {{ width: 105mm; height: 216mm; }}
body.bleed .frame > .face {{ margin: 0; }}
body.bleed .guide {{ display: block; }}
body.noph .ph {{ outline: none; }}
.notes {{ display: grid; gap: 10px; max-width: 80ch; min-width: 0; }}
.notes .what {{ font-size: 15px; }}
.notes dl {{ display: grid; gap: 8px; font-size: 14px; }}
.notes dl div {{ display: grid; grid-template-columns: 76px 1fr; gap: 12px; }}
.notes dt {{ color: var(--sub); font-size: 12px; letter-spacing: .1em; text-transform: uppercase; padding-top: 2px; }}
.open {{ margin-top: 44px; background: var(--panel); border: 1px solid var(--line); padding: 22px; max-width: 80ch; }}
.open h2 {{ font-family: 'Cormorant Garamond', Georgia, serif; font-weight: 400; font-size: 28px; }}
.open ol {{ margin: 10px 0 0 20px; display: grid; gap: 8px; }}
@media (max-width: 760px) {{ .m-card .frame {{ zoom: 1.05; }} .m-a5 .frame {{ zoom: .6; }} .m-dl .frame {{ zoom: .6; }} .notes dl div {{ grid-template-columns: 1fr; gap: 2px; }} }}
@media (max-width: 400px) {{ .m-card .frame {{ zoom: .95; }} body.bleed .m-card .frame {{ zoom: .88; }} .variant {{ padding: 16px; }} }}
</style>
<div class="wrap">
  <h1 class="t">Визитки и листовки LA Fit Studio</h1>
  <p class="intro">Три варианта визиток и три варианта листовок в фирменном стиле сайта lafit.studio: фиолетовая палитра, Cormorant Garamond и Inter. Логотип на визитках A, B и листовках 1, 2 повторяет логотип сайта один в один: тот же шрифт и начертание, те же межбуквенные интервалы и пропорции подписи. Все контакты взяты с сайта и проверены 2 декабря 2026. Розовым в квадратных скобках отмечены заглушки, которые нужно заполнить перед печатью. Макеты показаны в реальных пропорциях, PDF для типографии лежат рядом.</p>
  <div class="specs"><span><b>Визитка</b> 85×55 мм, файл 91×61 мм</span><span><b>A5</b> 148×210 мм, файл 154×216 мм</span><span><b>DL</b> 99×210 мм, файл 105×216 мм</span><span><b>Вылеты</b> 3 мм, безопасное поле 4–5 мм</span></div>
  <div class="toolbar">
    <label><input type="checkbox" id="bleedToggle"> Показать вылеты и безопасное поле</label>
    <span class="lg"><span><i></i>линия реза</span><span><i class="s"></i>безопасное поле</span></span>
  </div>
  <h2 class="sec">Визитки <small>рекомендую A</small></h2>
  {section("cards")}
  <h2 class="sec">Листовки <small>рекомендую 1, вторая очередь 2</small></h2>
  {section("flyers")}
  <section class="open"><h2>Перед печатью</h2><ol>
    <li>Логотип. На сайте шрифтовой логотип «LA FIT STUDIO», а на стене в зале другой: LA·FIT с подчёркиванием. Визитка C и листовка 3 используют настенный вариант, остальные макеты используют логотип сайта. Если есть официальный векторный файл (AI, SVG или PDF), подставлю его.</li>
    <li>Цвет. Файлы в RGB. Попросите типографию перевести в CMYK и сделать пробный оттиск: насыщенный фиолетовый в CMYK становится темнее и тусклее.</li>
    <li>Расписание на листовках 1 и 3 взято с сайта (ноябрь 2026). Перед тиражом сверить и проставить дату.</li>
    <li>Для учёта отклика можно сделать отдельные QR с UTM-метками для каждой листовки. Тогда в аналитике сайта будет видно, какая листовка приводит людей.</li>
  </ol></section>
</div>
<script>
(function(){{
  var t=document.getElementById('bleedToggle');
  t.addEventListener('change',function(){{document.body.classList.toggle('bleed',t.checked);}});
}})();
</script>
'''
(ROOT / "preview/index.html").write_text(page)
print("written", len(page))
