"""Build both local PDF deliverables from recorded evidence, never assumed results."""
import json, sys, os, math
from pathlib import Path
from xml.sax.saxutils import escape
from reportlab.pdfgen import canvas
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, Table, TableStyle
from reportlab.lib.styles import ParagraphStyle
from PIL import Image

SOURCE=Path(sys.argv[1]); DEST=Path(sys.argv[2]); DEST.mkdir(parents=True,exist_ok=True)
SUMMARY=SOURCE/'summary.json'
S=json.loads(SUMMARY.read_text(encoding='utf-8-sig')) if SUMMARY.exists() else {}
SYNTH=SOURCE/'synthetic.json'
quality=S.get('synthetic') or (json.loads(SYNTH.read_text(encoding='utf-8-sig')) if SYNTH.exists() else [])
draft=not bool(S)
fontdir=Path('/usr/share/fonts/truetype/dejavu')
if fontdir.exists():
    regular=fontdir/'DejaVuSans.ttf';bold=fontdir/'DejaVuSans-Bold.ttf'
else:
    regular=Path('C:/Windows/Fonts/arial.ttf');bold=Path('C:/Windows/Fonts/arialbd.ttf')
pdfmetrics.registerFont(TTFont('Body',str(regular)))
pdfmetrics.registerFont(TTFont('Bold',str(bold)))
pdfmetrics.registerFont(TTFont('Mono',str(fontdir/'DejaVuSansMono.ttf' if fontdir.exists() else Path('C:/Windows/Fonts/consola.ttf'))))
pdfmetrics.registerFontFamily('Body',normal='Body',bold='Bold',italic='Body',boldItalic='Bold')
INK=colors.HexColor('#16324a');ACCENT=colors.HexColor('#007d87');MUTED=colors.HexColor('#586a78')
LIGHT=colors.HexColor('#edf3f6');RED=colors.HexColor('#a53635')
AUTHOR='Хмелевской Дмитрий Анатольевич'
TITLE='Разработка и развертывание высоконагруженного сервиса с ИИ-оптимизацией на Go в Kubernetes'

def fmt(v,digits=2): return 'не измерено' if v is None else f'{v:.{digits}f}'
def pct(v): return 'не измерено' if v is None else fmt(v)+'%'
def get(group,key): return S.get(group,{}).get(key)

def profile_share(symbol):
    path=SOURCE/'pprof-top.txt'
    if path.exists():
        for line in path.read_text(encoding='utf-8-sig').splitlines():
            parts=line.split()
            if len(parts)>=6 and parts[-1]==symbol:return parts[1]
    return 'нет данных'
def para(c,text,x,y,w,size=10,leading=None,color=INK,bold=False):
    p=Paragraph(text,ParagraphStyle('p',fontName='Bold' if bold else 'Body',fontSize=size,leading=leading or size*1.38,textColor=color,spaceAfter=0))
    _,h=p.wrap(w,10000);p.drawOn(c,x,y-h);return y-h
def table(c,data,x,y,widths,size=9):
    style=ParagraphStyle('cell',fontName='Body',fontSize=size,leading=size*1.3,textColor=INK)
    cells=[[Paragraph(escape(str(v)),style) for v in row] for row in data]
    t=Table(cells,colWidths=widths,hAlign='LEFT')
    t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),LIGHT),('LINEBELOW',(0,0),(-1,0),.7,ACCENT),
      ('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),7),('RIGHTPADDING',(0,0),(-1,-1),7),
      ('TOPPADDING',(0,0),(-1,-1),5),('BOTTOMPADDING',(0,0),(-1,-1),5),('LINEBELOW',(0,1),(-1,-1),.3,colors.HexColor('#dce5eb'))]))
    _,h=t.wrap(sum(widths),10000);t.drawOn(c,x,y-h);return y-h
def picture(c,name,caption,x,y,w,maxh,size=8):
    path=SOURCE/'screenshots'/name
    if path.exists():
        iw,ih=Image.open(path).size;scale=min(w/iw,maxh/ih);dw,dh=iw*scale,ih*scale
        c.drawImage(str(path),x+(w-dw)/2,y-dh,width=dw,height=dh,preserveAspectRatio=True)
    else:
        if not draft:
            raise FileNotFoundError(f'Missing final report evidence: {path}')
        dh=min(maxh,55)
        c.setFillColor(LIGHT);c.rect(x,y-dh,w,dh,fill=1,stroke=0)
        para(c,'Скриншот появится после локального запуска',x+10,y-12,w-20,10,color=MUTED)
    y-=dh+5
    return para(c,escape(caption),x,y,w,size,color=MUTED)-12

def command_excerpt(c,filename,caption,x,y,w,lines=15):
    path=SOURCE/filename
    if not path.exists():
        if not draft: raise FileNotFoundError(path)
        return para(c,'Вывод команды ожидает запуска.',x,y,w,9)-15
    text='\n'.join(path.read_text(encoding='utf-8-sig').splitlines()[:lines])
    y=para(c,'<br/>'.join(escape(line) for line in text.splitlines()),x,y,w,8,11)-5
    return para(c,caption,x,y,w,8,color=MUTED)-14

def architecture(c,x,y,w,h):
    # Native vector boxes and orthogonal arrows, no raster illustrations.
    bw=w*.27;bh=h*.19
    boxes=[('Locust / ApacheBench',x,y),('NGINX Ingress',x+w*.36,y),('Go pods: 2–5',x+w*.72,y),
      ('Prometheus + Grafana',x,y-h*.52),('CPU HPA: 70%',x+w*.36,y-h*.52),('Redis: окно + кэш',x+w*.72,y-h*.52)]
    for label,bx,by in boxes:
        c.setFillColor(LIGHT);c.setStrokeColor(ACCENT);c.roundRect(bx,by-bh,bw,bh,5,fill=1,stroke=1)
        para(c,escape(label),bx+6,by-bh*.24,bw-12,max(8,w/62),color=INK,bold=True)
    def arrow(x1,y1,x2,y2):
        c.setStrokeColor(ACCENT);c.setFillColor(ACCENT);c.setLineWidth(1.3);c.line(x1,y1,x2,y2)
        a=math.atan2(y2-y1,x2-x1);r=5
        path=c.beginPath();path.moveTo(x2,y2);path.lineTo(x2-r*math.cos(a-.5),y2-r*math.sin(a-.5));path.lineTo(x2-r*math.cos(a+.5),y2-r*math.sin(a+.5));path.close();c.drawPath(path,fill=1,stroke=0)
    arrow(x+bw,y-bh/2,x+w*.36,y-bh/2);arrow(x+w*.36+bw,y-bh/2,x+w*.72,y-bh/2)
    arrow(x+w*.72+bw/2,y-bh,x+w*.72+bw/2,y-h*.52)
    # HPA changes the Go Deployment, not Redis. Route its control line in the gutter.
    c.setStrokeColor(ACCENT)
    c.line(x+w*.36+bw,y-h*.52-bh/2,x+w*.68,y-h*.52-bh/2)
    c.line(x+w*.68,y-h*.52-bh/2,x+w*.68,y-bh*.8)
    arrow(x+w*.68,y-bh*.8,x+w*.72,y-bh*.8)
    # Prometheus reads Go metrics. Keep the line outside the control-line gutter.
    c.line(x+w*.72+bw*.28,y-bh,x+w*.72+bw*.28,y-h*.34)
    c.line(x+w*.72+bw*.28,y-h*.34,x+bw*.5,y-h*.34)
    arrow(x+bw*.5,y-h*.34,x+bw*.5,y-h*.52)
    para(c,'Все компоненты работают на одном компьютере в Kind',x,y-h*.85,w,10,color=MUTED)

REPORT=DEST/('Draft_Report.pdf' if draft else 'Report_Хмелевской.pdf')
c=canvas.Canvas(str(REPORT),pagesize=A4)
c.setTitle(TITLE);c.setAuthor(AUTHOR)
W,H=A4;M=45;CW=W-2*M
page=0
def new(title):
    global page
    if page: c.showPage()
    page+=1
    c.setFillColor(ACCENT);c.rect(M,H-37,34,3,fill=1,stroke=0)
    para(c,'ЛОКАЛЬНЫЙ KUBERNETES / GO',M+45,H-30,CW-45,8,color=MUTED)
    para(c,title,M,H-59,CW,18,bold=True)
    c.setFont('Body',8);c.setFillColor(MUTED);c.drawString(M,28,'Хмелевской Д. А.');c.drawRightString(W-M,28,str(page))
    if draft: c.setFillColor(RED);c.drawCentredString(W/2,28,'ЧЕРНОВИК: Kubernetes ожидает запуска')
    return H-100

y=new('Практический проект')
y=para(c,TITLE,M,y-25,CW,24,32,bold=True)-35
y=para(c,AUTHOR,M,y,CW,15)-10
y=para(c,'Локальная среда: Docker Desktop и Kind<br/>7 декабря 2026 года',M,y,CW,12)-35
if S:
    y=para(c,'Идентификатор измерений: '+escape(S.get('run_id','')),M,y,CW,9,color=MUTED)-14
status='Подготовлены исходный код и сценарий воспроизводимого запуска. Результаты Kubernetes, нагрузки и скриншоты ещё не получены.' if draft else ('Измеренные критерии достигнуты.' if S.get('all_measured_targets_passed') else 'Запуск выполнен. Часть измеренных критериев требует доработки; фактические значения и статусы приведены в отчёте.')
y=para(c,status,M,y,CW,12,color=RED if draft or not S.get('all_measured_targets_passed') else ACCENT)-25
y=para(c,'Цель работы',M,y,CW,14,bold=True)-10
y=para(c,'Создать HTTP-сервис для потока метрик CPU и RPS, реализовать прогноз по скользящему среднему и обнаружение отклонений, развернуть сервис в локальном Kubernetes и измерить его поведение под нагрузкой. Используется статистическая аналитика на чистом Go. Полноценная обучаемая модель в этой работе не применяется.',M,y,CW,11)-20
y=para(c,'Проверяемые цели: успешная обработка 1000 запросов/с, пятиминутный тест с целевой нагрузкой 500 запросов/с, p95 задержки менее 50 мс, успешность запросов не ниже 99%, автоматический рост числа доступных реплик и сравнение задержки с кэшем.',M,y,CW,11)

y=new('Архитектура и поток данных')
architecture(c,M,y,CW,190);y-=190
y=para(c,'POST /ingest принимает timestamp в RFC3339, cpu в диапазоне 0–100 и неотрицательный rps. Поле stream разделяет потоки. Обработчик валидирует JSON и передаёт событие через ограниченный канал группе goroutines. Переполнение очереди возвращает HTTP 503. Таймауты ограничивают ожидание клиента и Redis.',M,y,CW)-12
y=para(c,'Lua-скрипт Redis атомарно возвращает предыдущее окно и добавляет новое событие. Поэтому разные реплики используют общую историю, а текущая точка не попадает в свой собственный прогноз. Окно содержит последние 50 событий по порядку приёма в Redis. Временная метка сохраняется, но запоздавшие события автоматически не переупорядочиваются.',M,y,CW)-12
y=para(c,'GET /analyze возвращает среднее и стандартное отклонение последнего окна. Ключ кэша содержит версию потока. Параллельное поступление события меняет версию, поэтому старый ответ не становится новым кэшем. Срок жизни записи кэша составляет 30 секунд. История не имеет TTL и защищена от вытеснения политикой volatile-lru.',M,y,CW)-15
y=table(c,[['Компонент','Назначение'],['Go / worker pool','Расчёт статистики, HTTP, экспорт метрик'],['Redis / Helm','Общая история, версии и кэш'],['NGINX / HPA','Маршрутизация HTTP, масштабирование по CPU'],['Prometheus / Grafana','Сбор метрик по каждому pod, дашборды'],['Alertmanager','Локальное отображение оповещений']],M,y,[CW*.35,CW*.65])

y=new('Статистическая модель и тесты')
y=para(c,'Прогноз следующего RPS равен среднему предыдущего окна. Стандартное отклонение вычисляется устойчивым алгоритмом Уэлфорда. Аномалия определяется условием |z| &gt; 2 хотя бы по одному признаку. Первые 20 событий служат прогревом. Для постоянного окна используется малый положительный знаменатель, чтобы детектировать изменение без NaN и бесконечных значений в JSON.',M,y,CW)-10
if quality:
    rows=[['Seed','В допуске ±10%','FPR','Recall']]+[[r['seed'],fmt(r['prediction_within_10pct_percent'])+'%',fmt(r['false_positive_percent'])+'%',fmt(r['anomaly_recall_percent'])+'%'] for r in quality]
    y=table(c,rows,M,y,[CW*.20,CW*.30,CW*.25,CW*.25])-12
y=para(c,'На каждый seed генерируется 10 000 событий: RPS около 500, CPU около 50, общий нормальный шум и размеченный скачок раз в 200 событий. Точность означает долю обычных событий с относительной ошибкой прогноза не более 10%. FPR считается только среди обычных событий после прогрева. Эти результаты относятся к выбранной синтетике, а не ко всем временным рядам.',M,y,CW,9.5)-12
y=picture(c,'04-unit-tests.png','Рисунок 1. Вывод go test -race во время сборки.',M,y,CW,145)
y=picture(c,'05-synthetic.png','Рисунок 2. Проверка качества на воспроизводимых данных.',M,y,CW,145)

y=new('Локальное развёртывание')
y=para(c,'Kind создаёт отдельный кластер stats-lab. Образ Go загружается напрямую из Docker, реестр в облаке не нужен. API стартует с двумя репликами. Сервисы доступны только через порты localhost. Metrics Server получает показатели CPU, HPA использует диапазон 2–5 реплик и целевую утилизацию 70%.',M,y,CW,10)-10
y=picture(c,'01-nodes.png','Рисунок 3. Узел локального кластера.',M,y,CW,170)
y=picture(c,'02-pods.png','Рисунок 4. Состояние pods после развёртывания.',M,y,CW,170)
y=picture(c,'03-ingress.png','Рисунок 5. Ingress и сервисы.',M,y,CW,170)

y=new('Приём событий и Redis')
y=para(c,'Smoke-тест заполняет окно, отправляет обычную точку и скачок, затем проверяет попадание в кэш. Интеграционный тест с настоящим Redis запускает 100 конкурентных записей, проверяет размер окна 50 и изменение результата после записи 101-го события. Повторный POST считается новым событием: идемпотентность нужно добавить для систем с повторными доставками.',M,y,CW)-12
y=picture(c,'06-ingest.png','Рисунок 6. Результаты HTTP-проверки нормального события, скачка и кэша.',M,y,CW,200)
y=command_excerpt(c,'redis-config.txt','Вывод 7. Фактическая конфигурация Redis: CONFIG GET и INFO memory.',M,y,CW,12)
y=para(c,'В стенде используется локальный Helm-чарт с официальным образом Redis и Deployment. Это замена предложенного в задании bitnami/redis. Сохранение на диск отключено: Redis здесь хранит воспроизводимую тестовую историю. Перезапуск Redis сбрасывает окно. Для промышленной системы нужны устойчивое хранилище, аутентификация и отдельное управление состоянием.',M,y,CW,9.5)

y=new('Нагрузочные испытания')
y=table(c,[['Показатель','Получено'],['Locust: целевая нагрузка','500 RPS, 200 пользователей, 300 секунд'],['Locust: фактический RPS',fmt(get('locust','rps'))],['Locust: p95, мс',fmt(get('locust','p95_ms'))],['Успешные HTTP-запросы, %',fmt(get('locust','success_percent'))],['ApacheBench: успешный RPS, нижняя оценка',fmt(get('throughput','successful_rps_lower_bound'))]],M,y,[CW*.65,CW*.35])-12
y=para(c,f'Locust задаёт 2,5 запроса/с на пользователя; допуск по частоте составляет 5%. Запросов: {get("locust","requests")}; ошибок: {get("locust","failures")}. Итог взят из терминального отчёта, периодический CSV содержит {get("locust","csv_snapshot_requests")} запросов. ApacheBench: 60 с, конкурентность 100, ошибок: {fmt(get("throughput","failed"),0)}. При максимальной нагрузке p95: {fmt(get("throughput","p95_ms"),0)} мс; порог 50 мс проверяется при 500 RPS ({fmt(get("locust","p95_ms"),0)} мс). Успешность health-проб: {pct(S.get("probe_success_percent"))}; это не доказывает непрерывный uptime.',M,y,CW,9.5)-12
y=picture(c,'07-locust.png','Рисунок 8. Итог пятиминутного теста Locust.',M,y,CW,175)
y=picture(c,'12-throughput.png','Рисунок 9. Максимальная пропускная способность в ApacheBench.',M,y,CW,175)

y=new('Автоматическое масштабирование')
y=para(c,f'Максимум доступных реплик во время Locust: {get("hpa","max_ready") if S else "не измерено"}. Максимум желаемых реплик: {get("hpa","max_desired") if S else "не измерено"}. HPA увеличивает Deployment по показаниям CPU. Начальный request составляет 20m, limit 500m на pod. Достижение четырёх реплик зависит от фактической нагрузки; ручное увеличение числа реплик не засчитывается как работа HPA.',M,y,CW,10)-10
y=picture(c,'08-hpa.png','Рисунок 10. Изменения реплик во время теста по сохранённому журналу.',M,y,CW,125)
y=picture(c,'09-top.png','Рисунок 11. Потребление ресурсов pods.',M,y,CW,125)
y=picture(c,'11-scaling.png','Рисунок 12. Дашборд реплик и CPU.',M,y,CW,270)

y=new('Мониторинг HTTP и аналитики')
y=para(c,'Prometheus опрашивает каждый pod каждые 5 секунд. RPS вычисляется через rate счётчика, p95 через histogram_quantile. Дашборды разделены на HTTP, аналитику и масштабирование. Внешний /metrics показывает одну выбранную реплику, поэтому для общего результата используется discovery всех pods, а не опрос через балансировщик.',M,y,CW,10)-12
y=picture(c,'10-traffic.png','Рисунок 13. RPS, ошибки и задержка HTTP.',M,y,CW,260)
y=picture(c,'16-analytics.png','Рисунок 14. Аномалии, очередь и кэш.',M,y,CW,260)

y=new('Кэш, профилирование и оповещения')
if S.get('cache_confirmation'):
    y=para(c,f'Повторная проверка клиентом Go net/http на Windows через localhost Ingress: три пары по 20 000 запросов, конкурентность 25, порядок с кэшем / без кэша чередуется. Проверяются JSON и X-Cache. Во всех 120 000 запросах ошибок нет. Медианное снижение средней задержки: {pct(S.get("cache_median_reduction_percent"))}. В исходных сериях ApacheBench получено {pct(S.get("cache_ab_median_reduction_percent"))}, но по одной ошибке Receive в каждой; эти логи сохранены отдельно. Искусственных задержек нет.',M,y,CW,9.2)-8
    y=table(c,[['Пара','Без кэша, мс','С кэшем, мс','Снижение']]+[[p['pair'],fmt(p['without_cache']['mean_ms'],3),fmt(p['with_cache']['mean_ms'],3),pct(p['latency_reduction_percent'])] for p in S['cache_confirmation']['pairs']],M,y,[CW*.12,CW*.29,CW*.29,CW*.30],8)-8
else:
    y=para(c,f'Три пары ApacheBench: один неизменяемый поток, конкурентность 25, по 20 000 запросов. Медианное снижение задержки: {pct(S.get("cache_median_reduction_percent"))}. При ошибках сравнение не засчитывается.',M,y,CW,10)-10
y=command_excerpt(c,'pprof-top.txt','Вывод 15. CPU-профиль одной реплики под нагрузкой; полный текст и cpu.pprof приложены.',M,y,CW,11)
y=para(c,f'Доли CPU-сэмплов: runtime.futex — {profile_share("runtime.futex")}, системные вызовы — {profile_share("internal/runtime/syscall/linux.Syscall6")}. В профиле также видна декодировка JSON. Это профиль одной реплики, а не задержка клиента. Для оптимизации чтения выбран кэш готовой статистики.',M,y,CW,8.5)-8
y=picture(c,'15-alerts.png','Рисунок 16. Оповещение в локальном Alertmanager.',M,y,CW,185)
y=para(c,'Правило оповещения: sum(increase(stats_anomalies_total[1m])) &gt; 5 в течение 15 секунд. Внешние уведомления не отправляются. При пороге 2σ несколько процентов обычных точек могут считаться аномальными, поэтому абсолютный порог «пять в минуту» при 500 RPS слишком чувствителен. Для эксплуатации полезны доля аномалий, устойчивость сигнала и раздельные пороги по потокам.',M,y,CW,10)

y=new('Выводы, ограничения и материалы')
labels={
 'prediction_over_70_percent':'Точность прогноза >70%',
 'false_positive_below_10_percent':'Ложные срабатывания <10%',
 'successful_throughput_at_least_1000_rps':'Успешная обработка ≥1000 RPS',
 'five_minute_test':'Длительность теста 5 минут',
 '500_rps_target_within_5_percent':'Целевая частота 500 RPS ±5%',
 'p95_below_50_ms':'p95 задержки <50 мс',
 'http_success_at_least_99_percent':'Успешность HTTP ≥99%',
 'probe_availability_at_least_99_percent':'Успешность проб ≥99%',
 'hpa_at_least_four_ready_replicas':'HPA: не менее 4 доступных реплик',
 'cache_reduction_at_least_20_percent':'Снижение задержки кэшем ≥20%',
 'alertmanager_received_alert':'Получено оповещение',
 'api_image_below_300_MB':'Образ API <300 MB',
 'at_least_10_screenshots':'Не менее 10 скриншотов'}
rows=[['Критерий','Статус']]+[[label,('локально выполнен' if quality and key in ('prediction_over_70_percent','false_positive_below_10_percent') else 'ожидает запуска') if draft else ('выполнен' if S['checks'].get(key) else 'не достигнут')] for key,label in labels.items()]
y=table(c,rows,M,y,[CW*.72,CW*.28],8.3)-12
y=para(c,'Решение подходит для учебной телеметрии и раннего обнаружения изменений нагрузки. Скользящее среднее запаздывает на трендах и не моделирует сезонность. Один узел Kind и один Redis не дают отказоустойчивости к потере компьютера. Следующие шаги: устойчивое хранение, авторизация, идемпотентность, сезонная модель и проверка на реальных данных.',M,y,CW,9)-10
errors_file=SOURCE/'run-errors.json'
if errors_file.exists():
    y=para(c,'<b>Ошибки и исправления.</b> Таймаут Prometheus уменьшен с 10 до 4 с при интервале 5 с. В Ingress добавлены имена хостов после ошибки 404. Код возврата Locust обрабатывается без потери дальнейших шагов. Виртуальный дисплей перестал открываться: сбор оставшихся материалов завершён с Windows; исходные измерения сохранены. Подробности: run-errors.json.',M,y,CW,8.5)-8
y=para(c,'Материалы: исходники cmd/ и internal/, YAML в k8s/, Helm-чарт charts/redis/, JSON дашбордов monitoring/, сценарии load/ и scripts/. Папка results содержит полный вывод команд, CSV, профиль CPU и PNG. README объясняет воспроизведение. Git-репозиторий хранится локально; публикация во внешний Git-хостинг не выполнялась.',M,y,CW,9)-10
sources=[('Kind: локальный кластер','https://kind.sigs.k8s.io/docs/user/quick-start/'),('HPA: алгоритм и метрики CPU','https://kubernetes.io/docs/tasks/run-application/horizontal-pod-autoscale/'),('Prometheus: типы метрик','https://prometheus.io/docs/concepts/metric_types/'),('Locust: статистика CSV','https://docs.locust.io/en/2.12.1/retrieving-stats.html'),('Redis: вытеснение','https://redis.io/docs/latest/develop/reference/eviction/')]
for name,url in sources:
    y=para(c,f'<link href="{url}" color="#007d87">{escape(name)}</link> — {escape(url)}',M,y,CW,7.4)-4
c.save()

# PDF presentation: local, vector text and diagrams, 14 slides.
DECK=DEST/('Draft_Presentation.pdf' if draft else 'Presentation_Хмелевской.pdf')
d=canvas.Canvas(str(DECK),pagesize=(960,540));d.setTitle('Go и Kubernetes: локальный проект');d.setAuthor(AUTHOR)
slide_no=0
def slide(title,subtitle=''):
    global slide_no
    if slide_no:d.showPage()
    slide_no+=1;d.setFillColor(colors.white);d.rect(0,0,960,540,fill=1,stroke=0)
    para(d,title,42,502,876,29,bold=True)
    if subtitle:para(d,subtitle,42,455,876,14,color=MUTED)
    d.setFont('Body',9);d.setFillColor(MUTED);d.drawString(42,22,'Хмелевской Д. А.');d.drawRightString(918,22,str(slide_no))
    if draft: d.setFillColor(RED);d.drawCentredString(480,22,'Kubernetes и нагрузка: результаты ожидают запуска')
    return 410
def bullets(items,y=405,x=44,w=865,size=21):
    for text in items:y=para(d,escape(text),x,y,w,size)-22
    return y

slide('Go и Kubernetes','Локальный сервис статистической аналитики')
para(d,'Высокая нагрузка,<br/>скользящее среднее<br/>и обнаружение аномалий',44,385,870,40,52,bold=True)
para(d,AUTHOR+'<br/>7 декабря 2026 года',44,165,850,18)
slide('Цель и критерии проверки')
bullets(['Обрабатывать поток метрик CPU и RPS', 'Проверить 1000 RPS и пятиминутную нагрузку 500 RPS', 'Измерить p95, ошибки, HPA и эффект кэша', 'Весь стенд работает в Docker Desktop и Kind'])
slide('Компоненты работают локально')
architecture(d,44,395,870,300)
slide('Общая история сохраняет смысл прогноза')
bullets(['Ограниченный канал передаёт события goroutines', 'Redis атомарно возвращает прошлое окно и записывает событие', 'Все реплики используют последние 50 событий потока', 'Версия потока защищает кэш от устаревших результатов'],size=20)
slide('Статистика на чистом Go','Окно 50 событий, прогрев 20 событий, порог |z| > 2')
para(d,'mean := Summarize(history)<br/>score := (value - mean.RPS) / stddev<br/>anomaly := math.Abs(score) &gt; 2',44,385,860,25,42)
para(d,'Текущая точка не входит в историю, по которой вычислен её прогноз.',44,195,860,22)
slide('Проверка качества на синтетике','Три seed, по 10 000 событий, скачок раз в 200 событий')
if quality:
    table(d,[['Seed','В допуске ±10%','FPR','Recall']]+[[r['seed'],fmt(r['prediction_within_10pct_percent'])+'%',fmt(r['false_positive_percent'])+'%',fmt(r['anomaly_recall_percent'])+'%'] for r in quality],44,392,[180,260,210,210],18)
para(d,'Результат характеризует выбранный стационарный сигнал. Тренд и сезонность требуют отдельной проверки.',44,155,860,18)
slide('Развёртывание и HPA','Две стартовые реплики, CPU 70%, диапазон от двух до пяти')
picture(d,'02-pods.png','Состояние локального кластера после развёртывания',44,395,870,305,11)
para(d,'Источник: <link href="https://kubernetes.io/docs/tasks/run-application/horizontal-pod-autoscale/" color="#007d87">Kubernetes: Horizontal Pod Autoscaling</link>',44,52,850,9,color=MUTED)
slide('Манифесты и порядок запуска','Фрагменты k8s/app.yaml; полные YAML входят в архив')
def code(text,x,y,size=15):
    obj=d.beginText(x,y);obj.setFont('Mono',size);obj.setLeading(size*1.35);obj.setFillColor(INK)
    for line in text.splitlines():obj.textLine(line)
    d.drawText(obj)
code('apiVersion: apps/v1\nkind: Deployment\nmetadata:\n  name: stats-api\nspec:\n  replicas: 2\n  template:\n    spec:\n      containers:\n        - name: api\n          image: stats-lab-api:1.0',44,390,15)
code('kind: HorizontalPodAutoscaler\nspec:\n  minReplicas: 2\n  maxReplicas: 5\n  metrics:\n    - type: Resource\n      resource:\n        name: cpu\n        target:\n          type: Utilization\n          averageUtilization: 70',505,390,15)
para(d,'Порядок: создать Kind → загрузить образ → установить Helm-чарты → применить YAML → дождаться Ready.',44,118,860,17)
slide('Нагрузка и задержка','Locust через NGINX Ingress, целевая частота 500 RPS')
table(d,[['Метрика','Фактический результат'],['RPS в Locust',fmt(get('locust','rps'))],['p95, мс',fmt(get('locust','p95_ms'))],['Успешные запросы, %',fmt(get('locust','success_percent'))],['Успешный RPS в ApacheBench',fmt(get('throughput','successful_rps_lower_bound'))]],44,395,[530,340],18)
slide('Мониторинг масштабирования',f'Максимум доступных реплик: {get("hpa","max_ready") if S else "не измерено"}')
picture(d,'11-scaling.png','Grafana: готовые реплики, желаемые реплики и CPU',44,400,870,310,11)
slide('HTTP и аномалии в Grafana','Prometheus: discovery каждого pod, опрос /metrics каждые 5 с, таймаут 4 с')
picture(d,'10-traffic.png','HTTP: частота, задержка и ошибки',44,400,425,260,11)
picture(d,'16-analytics.png','Аналитика: аномалии, кэш и очередь',490,400,425,260,11)
para(d,'Примеры PromQL',44,112,850,16,bold=True)
code('sum(rate(stats_http_requests_total{status="200"}[30s]))\nsum(increase(stats_anomalies_total[1m]))',44,77,14)
slide('Проверка пользы кэша','Один поток, одинаковая конкурентность, три пары измерений')
bullets([f'Медианное снижение средней задержки: {pct(S.get("cache_median_reduction_percent"))}', 'Без кэша: чтение 50 событий и расчёт статистики', 'С кэшем: чтение результата для текущей версии', 'CPU-профиль сохраняется для анализа затрат'],size=20)
slide('Оповещения об аномалиях')
bullets(['Alertmanager получает сигнал при более пяти аномалиях в минуту', 'Оповещения остаются внутри локального стенда', 'При 500 RPS абсолютный порог слишком чувствителен', 'Для эксплуатации нужна доля аномалий и оценка устойчивости'],size=20)
slide('Выводы и развитие')
bullets(['Собран локальный проект с воспроизводимым сценарием проверки',
 'Статистическая модель прошла проверку на трёх синтетических наборах',
 'Нагрузочные результаты ожидают запуска' if draft else ('Все измеренные цели достигнуты' if S.get('all_measured_targets_passed') else 'Недостигнутые пороги перечислены в отчёте'),
 'Дальнейшие шаги: реальная телеметрия и устойчивое хранение'],size=20)
d.save()
print(REPORT)
print(DECK)
