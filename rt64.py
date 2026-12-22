#!/usr/bin/env python3
"""Real Travel 64. Рублей за 1 USD и 1 EUR. Редакция 1.1. Формат данных v1."""
import argparse
import asyncio
import datetime as dt
import decimal
import email.utils
import html.parser
import json
import os
import pathlib
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass

MSK = dt.timezone(dt.timedelta(hours=3))
FORMAT = 'realtravel64.rates.v1'
TTL = 10800
MONTHS = 'января февраля марта апреля мая июня июля августа сентября октября ноября декабря'.split()
# Первым указан наиболее конкретный общедоступный источник.
SITES = {
    'ambotis': ('Ambotis','https://online.ambotis.ru/search_tour','https://www.ambotis.ru/turagentstvam/informatsiya/kurs-valyut/'),
    'anex': ('Anex-Tour','https://agent.anextour.ru/','https://anextour.ru/'),
    'biblio': ('Biblio-Globus','https://export.bgoperator.ru/auto/auto-kurs.json'),
    'coral': ('Coral Travel','https://www.coral.ru/'),
    'fstravel': ('Fun&Sun','https://b2b.fstravel.com/search_tour','https://fstravel.com/'),
    'intourist': ('Intourist','https://intourist.ru/'),
    'itm': ('ITM Group','https://itmgroup.ru/msk/agentam/rates-history/'),
    'izi': ('Izi Tour','https://agent.izi.tours/?page_id=1667','https://online.izi.tours/search_tour'),
    'kazunion': ('Kazunion','https://online.kazunion.com/search_tour','https://kazunion.com/'),
    'loti': ('Loti','https://agency.loti.ru/Currency'),
    'oneclick': ('OneClick.Travel','https://b2b.oneclick.travel/search_tour'),
    'onetouch': ('OneTouch.Travel','https://b2b.onetouch.travel/'),
    'onlineexpress': ('OnlineExpress','https://www.online-express.ru/'),
    'pac': ('Pac Group','https://www.pac.ru/help/currency/','https://www.pac.ru/SMR/help/currency/'),
    'pegas': ('Pegas Touristik','https://agency.pegast.ru/'),
    'russianexpress': ('Russian Express','https://r-express.ru/fin-conditions/archive/'),
    'space': ('Space Travel','https://www.space-travel.ru/'),
    'sunmar': ('Sunmar Tour','https://www.sunmar.ru/'),
    'delfin': ('Дельфин','https://www.delfin-tour.ru/'),
    'clickvoyage': ('Клик вояж','https://clickvoyage.ru/archive-currency-rate/','https://clickvoyage.ru/'),
    'resort': ('Resort Holiday','https://resort-holiday.com/','https://search.resort-holiday.com/search_tour')
}
# Резервные таблицы запрашиваются только при необходимости и только один раз.
BACKUPS = {
    'tk': ('ТурКурс','https://tour-kurs.ru/'),
    'ko': ('Коптур','https://koptur.ru/kursy-valyut'),
    'ol': ('OllyTours','https://ollytours.online/kursy-valyut-turoperatorov/'),
    'ku': ('Купитур','https://kupitour.ru/kursy-valyut/'),
}
ALIASES = {
    'ambotis':'ambotis tours|амботис', 'anex':'анекс тур|anex tour|anex', 'biblio':'библио глобус|biblioglobus',
    'coral':'корал тревел|coral', 'fstravel':'фан сан|фан & сан|fun&sun (ru)', 'intourist':'интурист',
    'itm':'итм групп','izi':'изи тур','kazunion':'казюнион','loti':'лоти',
    'oneclick':'one click travel|onclick travel','onetouch':'one touch & travel|onetouch & travel',
    'onlineexpress':'online express','pac':'pac group','pegas':'пегас туристик',
    'russianexpress':'русский экспресс','space':'спейс тревел','sunmar':'санмар|sunmar',
    'delfin':'дельфин','clickvoyage':'click voyage','resort':'резорт холидей'
}
def now():
    return dt.datetime.now(MSK).replace(microsecond=0)
def flat(s):
    return ' '.join(s.replace('\u200b','').replace('\xad','').replace('\u200e','').split()).lower()
def slug(s):
    return re.sub('[^0-9а-яёa-z]','',flat(s))
LOOKUP = {slug(alias): k for k in SITES for alias in [SITES[k][0], *ALIASES[k].split('|')]}
def dmy(d):
    return d.strftime('%d.%m.%Y')
def dayrx(d, full=False):
    year = (r'\s+'+str(d.year)) if full else rf'(?:\s+{d.year})?(?!\s+\d{{4}}\b)'
    return rf'(?<!\d)0?{d.day}\s+{MONTHS[d.month-1]}' + year + r'\b'
def normdate(d):
    return rf'(?:{re.escape(dmy(d))}|{dayrx(d)})'
def age(t, ref):
    return (ref-t).total_seconds()
class Invalid(ValueError):
    pass
NUM = r'(\d{2,3}(?:[.,]\d{1,6})?)(?![.,]?\d)'
def num(s):
    s=str(s).strip().replace(',','.')
    if not re.fullmatch(r'\d{2,3}(?:\.\d{1,6})?',s) or not 20 <= float(s) <= 300:
        raise Invalid('нет рублёвого курса')
    return s
def cell(s):
    m=re.fullmatch(r'(?:1\s*)?(?:usd|eur|евро|доллар|\$|€)?\s*' + NUM + r'\s*(?:₽|руб\.?|р\.?|rub|rur)?',flat(s))
    if not m: raise Invalid('неоднозначная ячейка')
    return num(m[1])
def pair(a,b):
    u,e=num(a),num(b)
    if not 0.65<float(e)/float(u)<1.65: raise Invalid('проверить соотношение валют')
    return {'USD':u,'EUR':e}
def unique(pairs):
    options={tuple(decimal.Decimal(x[c]) for c in ('USD','EUR')): x for x in pairs}
    if len(options)>1: raise Invalid('на странице несколько разных курсов')
    if not options: raise Invalid('нет однозначной пары USD и EUR за сегодня')
    return next(iter(options.values()))
def checked(matches, reverse=False):
    result=[]
    for a,b in matches:
        try: result.append(pair(b,a) if reverse else pair(a,b))
        except Invalid: continue
    return unique(result)

@dataclass
class Page:
    text: str
    tables: list   # [(предыдущий заголовок, [[ячейка, ...], ...]), ...]
    visible: str = ''
    rendered: bool = False

class Parser(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.text, self.tables, self.stack, self.omit=[],[],[],[]
        self.head, self.title='',None
    def handle_starttag(self,tag,attrs):
        if tag in ('style','script','noscript','template','svg'):
            self.omit.append(tag)
        if self.omit: return
        if tag in ('h1','h2','h3','h4'): self.title=[]
        if tag=='table':
            rows=[]
            self.tables.append((self.head,rows))
            self.stack.append(rows)
        if not self.stack: return
        rows=self.stack[-1]
        if tag=='tr': rows.append([])
        elif tag in ('th','td') and rows: rows[-1].append([])
    def handle_endtag(self,tag):
        if self.omit:
            if self.omit[-1]==tag: self.omit.pop()
            return
        if tag=='table' and self.stack: self.stack.pop()
        if tag in ('h1','h2','h3','h4') and self.title is not None:
            self.head=flat(' '.join(self.title))
            self.title=None
    def handle_data(self,data):
        if self.omit: return
        self.text.append(data)
        if self.title is not None: self.title.append(data)
        if self.stack and self.stack[-1] and self.stack[-1][-1]:
            self.stack[-1][-1][-1].append(data)
def document(s):
    p=Parser()
    p.feed(s)
    p.close()
    tables=[(h,[[flat(' '.join(c)) for c in row] for row in rows]) for h,rows in p.tables]
    return Page(flat(' '.join(p.text)), tables)

def code(s):
    s=flat(s)
    if re.search(r'usd|доллар|\$',s) and not re.search(r'eur|евро|€',s): return 'USD'
    if re.search(r'eur|евро|€',s) and not re.search(r'usd|доллар|\$',s): return 'EUR'
    return ''
def dated_rows(page,d):
    matches=[]
    for _,rows in page.tables:
        indexes={}
        for row in rows:
            if len(row)<3: continue
            if re.search(r'\b(?:дата|date)\b',row[0]):
                indexes={}
                for i,x in enumerate(row[1:],1):
                    if code(x) and code(x) not in indexes: indexes[code(x)]=i
                continue
            if len(indexes)!=2 or not re.fullmatch(normdate(d),row[0]): continue
            if re.search(r'тенге|белорус|казах|драм|узбек|манат|сом|byn|kzt|₸', ' '.join(row)): continue
            try: matches.append(pair(cell(row[indexes['USD']]),cell(row[indexes['EUR']])))
            except (Invalid,IndexError): continue
    return unique(matches)

# Шапки российских сайтов без даты. Принимаются только рядом стоящие значения
# с обозначениями валют и контекстом курса, без цен туров, CB и прогноза.
SEP = r'\s*(?:[=:\-–—])?\s*'
USD, EUR = r'(?:usd|\$)',r'(?:eur|€)'
RUB = r'(?:₽|руб\.?|р\.|rub|rur)'
GAP = r'\s*(?:'+RUB+r')?\s*(?:[+−\-]?\d{1,2}[.,]\d+\s*%)?\s*[/|·,;]?\s*'
def extract_header(text):
    matches=[]
    for first,second,rev in ((USD,EUR,False),(EUR,USD,True)):
        pat=first+SEP+NUM+GAP+second+SEP+NUM
        for match in re.finditer(pat,text):
            a,b=match.groups()
            matches.append((b,a) if rev else (a,b))
    return checked(matches)
def amount_header(text):
    a=NUM+r'\s*'+USD+GAP+NUM+r'\s*'+EUR
    b=NUM+r'\s*'+EUR+GAP+NUM+r'\s*'+USD
    return checked(re.findall(a,text)+[(x,y) for y,x in re.findall(b,text)])
def labelled(text,d,require_rub=False):
    matches=[]
    for m in re.finditer(r'(?:внутренний |текущий )?курс(?:ы)?\s*(?:валют|оплаты|на сегодня|туроператора|на \d)|exchange rates?',text):
        block=text[m.start():m.end()+112]
        if re.search(r'прогноз|завтра|вчера|цб рф',text[max(0,m.start()-22):m.start()]): continue
        if re.search(r'\b\d{1,2}\s+(?:'+ '|'.join(MONTHS)+r')\b',block) and not re.search(dayrx(d),block): continue
        block=re.split(r'завтра|прогноз|вчера|архив',block)[0]
        if re.search(r'цб\b|\bkzt\b|\bbyn\b|тенге|₸|национальн',block): continue
        if require_rub and not re.search(RUB,block): continue
        dates=re.findall(r'(?<!\d)\d\d\.\d\d(?:\.\d{4})?(?!\d)',block)
        if any(v!=dmy(d) and v!=dmy(d)[:5] for v in dates if int(v[:2])<=31 and int(v[3:5])<=12): continue
        for fn in (extract_header,amount_header):
            try: matches.append(fn(block))
            except Invalid: pass
    return unique(matches)

def direct(key,page,d):
    s=page.text
    if key in ('onetouch','fstravel'):
        # В обеих агентских таблицах поле EUR может стоять перед USD.
        # При пустой сегодняшней строке не используем ни вчера, ни завтра.
        try:
            return dated_rows(page,d),'dated'
        except Invalid as exc:
            if 'несколько' in str(exc):
                raise
            if key=='onetouch' or re.search(r'\b(?:date|дата)\s+(?:eur|usd|€|\$)',s):
                raise Invalid('нет заполненной строки курса на '+dmy(d)) from exc
    if key=='biblio':
        x=json.loads(s)['currencies']
        if x['date']!=dmy(d): raise Invalid('дата выгрузки не сегодняшняя')
        rub=x.get('RUR',x.get('RUB'))
        values={cc:{num(a['value']) for a in rub if a['code']==cc} for cc in ('USD','EUR')}
        if any(len(v)!=1 for v in values.values()): raise Invalid('нет пары за рубли')
        return pair(*[next(iter(values[c])) for c in ('USD','EUR')]),'dated'
    if key=='pegas':
        date=re.escape(dmy(d)[:5])+rf'(?:\.{d.year})?(?![.\d])'
        return checked(re.findall(r'курс оплаты туров на\s+'+date+r'\s*:?\s*'+USD+SEP+NUM+r'\s*'+EUR+SEP+NUM,s)),'dated'
    if key=='delfin':
        return checked(re.findall(dayrx(d,True)+r'\s*курс на сегодня\s*:\s*'+NUM+r'\s*usd\s*'+NUM+r'\s*eur',s)),'dated'
    if key=='itm':
        return checked(re.findall(r'usd\s*'+NUM+r'\s*[·|•]\s*eur\s*'+NUM+r'\s*[·|•]\s*'+dayrx(d),s)),'dated'
    if key=='intourist' and re.search(r'курс валют\s+\d',s):
        pat=r'курс валют\s+'+dayrx(d,True)+r'\s+1\s*usd\s*=\s*'+NUM+r'\s*руб\.?\s+1\s*eur\s*=\s*'+NUM+r'\s*руб'
        return checked(re.findall(pat,s)),'dated'
    if key=='loti':
        rows=re.findall(re.escape(dmy(d))+r'\s+(usd|eur)\s+'+NUM,s)
        a,b=({num(n) for c,n in rows if c==currency} for currency in ('usd','eur'))
        if len(a)!=1 or len(b)!=1: raise Invalid('в LOTI нет единственной пары за сегодня')
        return pair(next(iter(a)),next(iter(b))),'dated'
    if key in ('ambotis','oneclick','pac','clickvoyage','izi','anex','kazunion','resort','coral','intourist','sunmar'):
        if key=='kazunion' and not re.search(r'₽|\brub\b|рубл',s):
            raise Invalid('отсутствует указание на российские рубли')
        if key=='pac' and not re.search(r'рубль|rub\b|₽',s):
            raise Invalid('не подтверждена рублёвая таблица PAC')
        try: return dated_rows(page,d),'dated'
        except Invalid as e:
            if 'несколько' in str(e) or key in ('ambotis','oneclick','pac'): raise
        if key in ('izi','anex','kazunion','resort','coral','intourist','sunmar'):
            # Наличие шапки с двумя числами само по себе недостаточно.
            if re.search(r'\b(?:дата|date)\s+(?:€|\$|usd|eur)',s):
                raise Invalid('нет строки за сегодня')
            return labelled(s,d,key=='kazunion'),'header'
    if key=='clickvoyage':
        if 'архив курса валют' in s and page.tables: raise Invalid('архив без строки на сегодня')
        return checked(re.findall(r'eur\s*'+NUM+r'\s*₽\s*(?:[+−\-]?\d+(?:[.,]\d+)?\s*%)?\s*usd\s*'+NUM+r'\s*₽',s),True),'header'
    if key=='onlineexpress':
        return checked(re.findall(r'\brub\s*=\s*eur\s*'+NUM+r'\s*/\s*usd\s*'+NUM,s),True),'header'
    if key=='russianexpress':
        if not re.search(r'₽|\brub\b',s): raise Invalid('не подтверждена российская валюта')
        return checked(re.findall(r'usd\s*'+NUM+r'\s*eur\s*'+NUM+r'\s*eur\s*/\s*usd',s)),'header'
    if key=='space':
        return checked(re.findall(r'курсы валют\s*:?\s*usd'+SEP+NUM+r'\s*'+RUB+r'\s*eur'+SEP+NUM+r'\s*'+RUB,s)),'header'
    if key=='fstravel':
        return checked(re.findall(r'eur\s*'+NUM+r'\s*usd\s*'+NUM+r'\s*история изменения курса',s),True),'header'
    raise Invalid('нет правила для оператора')

def backup(kind,p,ref):
    s=p.text
    if re.search('не удалось подтвердить актуальность|расчёт по нему отключ|данные устарели',p.visible or s):
        raise Invalid('сайт сообщает о неактуальных данных')
    when=ref
    if kind=='tk':
        m=re.search(r'последняя проверка курсов\s*:?\s*'+dayrx(ref,True)+r'\s+(?:г\.?\s+)?(?:в\s+)?(\d{1,2}):(\d\d)\s*мск',s)
        if not m: raise Invalid('нет времени проверки ТурКурса')
        when=ref.replace(hour=int(m[1]),minute=int(m[2]),second=0,microsecond=0)
        title='курсы валют туроператоров на сегодня\\s+'+dayrx(ref,True)
        ix=(1,2)
    elif kind=='ko':
        title=dayrx(ref)+r'\s*,?\s*сегодня'
        ix=(1,3)
    elif kind=='ku':
        m=re.search('обновлено\\s+'+re.escape(dmy(ref))+r'\s+(\d\d?):(\d\d)\s*мск',s)
        if not m: raise Invalid('нет времени проверки Купитура')
        when=ref.replace(hour=int(m[1]),minute=int(m[2]),second=0,microsecond=0)
        title='курс на\\s+'+re.escape(dmy(ref))
        ix=(1,3)
    elif kind=='ol':
        m=re.search(r'данные получены\s+(\d{4}-\d\d-\d\dt\d\d:\d\d:\d\d(?:\.\d+)?z)',s)
        if not m: raise Invalid('нет времени проверки OllyTours')
        when=dt.datetime.fromisoformat(m[1].upper().replace('Z','+00:00')).astimezone(MSK)
        title=None
        ix=(1,3)
    if when.date()!=ref.date() or not -120<=age(when,ref)<TTL:
        raise Invalid('время источника вне допустимого интервала')
    output={}
    for heading,rows in p.tables:
        if title and not re.search(title,heading): continue
        if not title and re.search('завтра|прогноз|вчера',heading): continue
        table={}
        enabled=False
        for row in rows:
            if len(row)<=max(ix): continue
            if 'туроператор' in row[0]:
                enabled=code(row[ix[0]])=='USD' and code(row[ix[1]])=='EUR'
                continue
            if not enabled: continue
            name=re.sub(r'самый выгодный|(?:www\.)?[a-z0-9.-]+\.(?:ru|com)\b','',row[0])
            k=LOOKUP.get(slug(name))
            if not k: continue
            try:
                vals=[re.split(r'\s*(?:мин\.|минимальный|макс\.|максимальный)',row[i])[0] for i in ix]
                z=pair(*map(cell,vals))
            except Invalid: continue
            table.setdefault(k,[]).append(z)
        if table:
            for k,values in table.items():
                try: output[k]=unique(values)
                except Invalid: pass
            break
    if not output: raise Invalid('нет подходящей таблицы за сегодня')
    return output,when

def trusted(target,original):
    host=urllib.parse.urlsplit(target)
    root='.'.join(urllib.parse.urlsplit(original).hostname.split('.')[-2:])
    return (host.scheme=='https' and (host.hostname==root or (host.hostname or '').endswith('.'+root))
            and host.port in (None,443) and not host.username)
class SameSite(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if not trusted(newurl,req.full_url): raise Invalid('переадресация на другой сайт')
        return super().redirect_request(req,fp,code,msg,headers,newurl)
def recent(headers,ref):
    stamp=headers.get('date')
    if stamp:
        t=email.utils.parsedate_to_datetime(stamp)
        if t and t.tzinfo and (age(t,ref)>TTL or age(t,ref)<-300):
            raise Invalid('устаревший HTTP-ответ')
    if int(headers.get('age','0'))>TTL: raise Invalid('устаревший HTTP-кеш')

def download(url):
    req=urllib.request.Request(url,headers={'Accept-Language':'ru-RU,ru;q=0.9','User-Agent':'RealTravel64/2.0 (+https://imrananver31-spec.github.io/realtravel/)'})
    with urllib.request.build_opener(SameSite).open(req,timeout=12) as res:
        recent(res.headers,now())
        data=res.read(7_000_001)
        if len(data)>7_000_000: raise Invalid('слишком большой ответ')
        try: return data.decode(res.headers.get_content_charset() or 'utf-8-sig')
        except UnicodeDecodeError: return data.decode('cp1251')

# DOM читается после загрузки страницы. Удаляем невидимые элементы и цены
# из вложенных таблиц. Подпись OllyTours с отметкой UTC берётся из caption.
DOM = """() => {
 const here=el=>!!(el && el.getClientRects().length && getComputedStyle(el).visibility!=='hidden');
 const elements=[...document.querySelectorAll('h1,h2,h3,h4,table')];
 let heading='';const tabs=[];
 for(const el of elements){
   if(!here(el))continue;
   if(el.tagName!=='TABLE'){heading=el.innerText;continue;}
   const rows=Array.from(el.rows).filter(here).map(r=>Array.from(r.cells).map(c=>here(c)?c.innerText:''));
   tabs.push([heading,rows]);
 }
 const visible=document.body?.innerText||'';
 const caps=[...document.querySelectorAll('caption')].map(e=>e.textContent).join(' ');
 return {visible, text: visible+' '+caps,tabs};
}"""
async def rendered(browser,url):
    context=await browser.new_context(locale='ru-RU',timezone_id='Europe/Moscow',accept_downloads=False,service_workers='block')
    try:
        page=await context.new_page()
        async def route(r):
            req=r.request
            if req.resource_type in ('image','media','font') or not req.url.startswith('https://'):
                return await r.abort()
            if req.is_navigation_request() and not trusted(req.url,url): return await r.abort()
            return await r.continue_()
        await context.route('**/*',route)
        res=await page.goto(url,wait_until='domcontentloaded',timeout=23000)
        if not res or not res.ok or not trusted(page.url,url): raise Invalid('нет публичной страницы')
        recent(res.headers,now())
        await page.wait_for_timeout(4400)
        if url==BACKUPS['ol'][1]:
            show=page.get_by_role('button',name=re.compile(r'^Показать всех\s*\(\d+\)',re.I))
            if await show.count()==1 and await show.is_visible():
                await show.click(timeout=2500)
                await page.wait_for_timeout(400)
        if url==SITES['intourist'][1]:
            try:
                await page.get_by_text(re.compile(r'1\s*USD\s*=',re.I)).first.wait_for(timeout=5500)
            except Exception:
                pass
        pages=[]
        for frame in page.frames[:12]:
            if not trusted(frame.url,url): continue
            doc=await frame.evaluate(DOM)
            pages.append(Page(flat(doc['text']),[(flat(h),[[flat(c) for c in r] for r in rows]) for h,rows in doc['tabs']],flat(doc['visible']),True))
        return pages
    finally:
        await context.close()

def issue(e):
    if isinstance(e,Invalid): return str(e)
    if isinstance(e,urllib.error.HTTPError): return 'HTTP '+str(e.code)
    if isinstance(e,urllib.error.URLError): return 'ошибка сети'
    return type(e).__name__
def dry_page(raw,k):
    return Page(raw,[]) if k=='biblio' else document(raw)
def record(vals,at,kind,name,url):
    return dict(**vals,checked=at.isoformat(timespec='seconds'),kind=kind,source=name,url=url)
def backup_choice(k,candidates):
    # В таблице Купитура выявлены расхождения с официальными таблицами
    # FUN&SUN и OneTouch. Для них используем только проверенные по форме
    # резервные источники. Для остальных операторов список не изменён.
    approved = {'fstravel': ('tk','ko','ol'), 'onetouch': ('ol',)}
    if k in approved:
        allowed = {BACKUPS[code][1] for code in approved[k]}
        candidates = [p for p in candidates if p.get('url') in allowed]
    if not candidates: return None
    # Не усредняем расхождения, допускаем округление до копейки.
    for cc in ('USD','EUR'):
        vals=[decimal.Decimal(z[cc]) for z in candidates]
        if max(vals)-min(vals)>decimal.Decimal('0.01'):
            detail=', '.join(str(z.get('source','резерв'))+' '+z[cc] for z in candidates)
            raise Invalid('расхождение свыше 1 коп. в '+cc+' ('+detail+')')
    return candidates[0]

async def collect(opts):
    start=now()
    notes={k:[] for k in SITES}
    prices={}
    browser=None
    engine=None
    limits=asyncio.Semaphore(5)
    browser_limit=asyncio.Semaphore(3)
    print('RT64 v1.1 · начало проверки',start.isoformat(),flush=True)
    if not opts.static:
        try:
            from playwright.async_api import async_playwright
            engine=await async_playwright().start()
            browser=await engine.chromium.launch(channel='chrome',headless=True,chromium_sandbox=True)
        except Exception as e:
            print('Браузер не запустился. Доступен только HTML и JSON.',type(e).__name__)
    async def get(k,url,other=False):
        def read(p):
            check=now()
            if other: return backup(k,p,check)
            values,kind=direct(k,p,check)
            return record(values,check,kind,SITES[k][0],url)
        failure=[]
        try:
            async with limits:
                raw=await asyncio.to_thread(download,url)
            result=read(dry_page(raw,k))
            if k=='ol' and browser and len(result[0])<15: raise Invalid('нужно развернуть таблицу')
            return result
        except Exception as e:
            failure.append(issue(e))
            if isinstance(e,urllib.error.HTTPError) and e.code in (401,403,429,451):
                raise Invalid(issue(e))
        if browser and k!='biblio':
            try:
                async with browser_limit:
                    pages=await asyncio.wait_for(rendered(browser,url),35)
                for page in pages:
                    try: return read(page)
                    except Exception as e: failure.append(issue(e))
            except Exception as e:
                failure.append(issue(e))
        raise Invalid(', '.join(dict.fromkeys(failure)))
    async def primary(k):
        for url in SITES[k][1:]:
            try:
                z=await get(k,url)
                prices[k]=z
                return
            except Exception as e:
                notes[k].append(urllib.parse.urlsplit(url).netloc+' — '+issue(e))
    async def extra(code):
        label,url=BACKUPS[code]
        try:
            data,t=await get(code,url,True)
            print(label,'подходящих строк',len(data))
            return {k:record(v,t,'backup',label,url) for k,v in data.items()}
        except Exception as e:
            print(label,'пропущен —', issue(e))
            return {}
    try:
        await asyncio.gather(*(primary(k) for k in SITES))
        if not opts.direct_only and len(prices)<len(SITES):
            others=await asyncio.gather(*(extra(code) for code in BACKUPS))
            for k in SITES:
                if k in prices: continue
                try:
                    choice=backup_choice(k,[r[k] for r in others if k in r])
                    if choice:
                        prices[k]=choice
                    elif k in ('fstravel','onetouch'):
                        notes[k].append('нет свежих данных в подходящих резервных таблицах')
                except Invalid as e:
                    notes[k].append(str(e))
    finally:
        if browser: await browser.close()
        if engine: await engine.stop()
    end=now()
    if start.date()!=end.date():
        raise Invalid('за время сбора сменился день, запустите ещё раз')
    fees={k:p for k,p in prices.items() if -120<=age(dt.datetime.fromisoformat(p['checked']),end)<TTL}
    return {'format':FORMAT,'date':end.date().isoformat(),'checked':end.isoformat(),'rates':fees},notes

def report(data,notes):
    records=data['rates']
    direct_n=sum(1 for r in records.values() if r['kind']!='backup')
    status=f"Курсы для {len(records)}/21 · напрямую {direct_n} · резерв {len(records)-direct_n} · вручную {21-len(records)}"
    print(status)
    lines=['## '+status+' · v1.1','',data['checked']+' (Москва)','',
           '| Оператор | USD | EUR | Источник | Время МСК |','|---|---:|---:|---|---|']
    for k,(label,url,*rest) in SITES.items():
        p=records.get(k)
        if p:
            state={'dated':'с датой','header':'без даты','backup':'резерв'}[p['kind']]
            lines.append(f"| {label} | {p['USD']} | {p['EUR']} | [{p['source']}]({p['url']}) · {state} | {p['checked'][11:16]} |")
        else: lines.append(f"| {label} | — | — | [нужен курс менеджера]({url}) | — |")
        print(label, p['USD']+' / '+p['EUR']+' · '+p['source'] if p else 'нет курса',flush=True)
    lines.extend(['','Время относится к проверке. Для резервной таблицы с отметкой времени взята её отметка.',
                  '','### Что проверить',''])
    for k,log in notes.items():
        if log and records.get(k,{}).get('kind') in (None,'backup'):
            lines.append('- '+SITES[k][0]+' — '+', '.join(log))
            print(k,*log)
    if os.getenv('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'],'a',encoding='utf-8') as f: f.write('\n'.join(lines)+'\n')

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--direct-only',action='store_true',help='только прямые источники')
    parser.add_argument('--static',action='store_true',help='работать без браузера')
    parser.add_argument('--output',default='rates.json')
    opts=parser.parse_args()
    data,notes=asyncio.run(collect(opts))
    report(data,notes)
    if not data['rates']:
        print('Не найдено ни одной проверенной пары. Проверьте доступность сайтов.',file=sys.stderr)
        return 2
    new=pathlib.Path(opts.output)
    tmp=new.with_suffix('.partial')
    tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2,sort_keys=True)+'\n',encoding='utf-8')
    tmp.replace(new)
    return 0
if __name__=='__main__': sys.exit(main())
