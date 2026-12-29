export default {
es: `
Motor|En uso ahora|Lo eligió quien empezó: {engine}.|Este idioma solo funciona en voz en vivo.|OpenAI solo habla 13 idiomas. Gemini habla más.|Se usa desde tu próxima frase.|{model} no puede con {lang}. Elige otro idioma o modelo.|No se pudo cambiar ahora.
Ningún motor puede traducir este par. Elige otros idiomas.|sin {lang}|Cambiado a {engine}, igual que la otra persona.|Abre este enlace en Chrome o Safari.|La voz en vivo no está disponible. Se usa por pasos.|Límite de voz en vivo alcanzado. Se usa por pasos.
Voz → texto → texto traducido → voz (3 pasos de IA)|Voz → voz traducida (1 modelo de IA, sin texto)|Reconocer {r} s · confirmar que terminaste {w} s · traducir {t} s · voz {v} s|Primer sonido {s} s después de empezar a hablar|Voz lista {s} s después de parar
Personalizado|Milisegundos|Modelo de voz|Elige los dos idiomas, pulsa Empezar y permite el micrófono.|Habla en cualquiera de los dos. La app sabe cuál es.|Suena la traducción. Para dejar de escuchar, toca el micro.
La otra persona|{name} (tú)|{name} habla|{who} te está esperando. Habla {them}. Tú hablarás {me}.|Llamada terminada|Traductor detenido
Duración {time}|Con {name}|Volver a unirse|Nadie habló en 5 minutos y la llamada terminó.|La llamada llegó a su límite de seguridad.|Se perdió la conexión y no se pudo recuperar.
{who} también habla {lang}. Elige otro idioma.|Los dos lados son {lang}. Cambia uno.|Tu micro sigue apagado hasta que se una.|Encender mi micrófono igualmente|Tu micro está encendido, pero aún no ha entrado nadie.|Invitación copiada. Incluye tu nombre, el enlace y el código.
No se pudo copiar. Selecciona el enlace y cópialo a mano.|Código copiado.|Cómo lo usas|Idiomas|Conversación|Transcripción|Un tiempo más largo espera más si haces muchas pausas.
Lo que la app hace ahora|Tú|La otra persona|¿Tradujo antes de que terminaras? Elige «{level}» para que espere más.|Cambiar a «{level}»|Esa parte no se oyó. Dilo otra vez.
`,
fr: `
Moteur|En cours|Choisi par la personne qui a démarré : {engine}.|Cette langue ne fonctionne qu'en voix en direct.|OpenAI ne parle que 13 langues. Gemini en parle plus.|Utilisé dès votre prochaine phrase.|{model} ne gère pas {lang}. Choisissez une autre langue ou un autre modèle.|Changement impossible pour le moment.
Aucun moteur ne traduit cette paire. Choisissez d'autres langues.|pas de {lang}|Passé à {engine}, comme l'autre personne.|Ouvrez ce lien dans Chrome ou Safari.|Voix en direct indisponible. Mode par étapes utilisé.|Limite de la voix en direct atteinte. Mode par étapes utilisé.
Parole → texte → texte traduit → voix (3 étapes d'IA)|Parole → parole traduite (1 modèle d'IA, sans texte)|Reconnaissance {r} s · attente de la fin {w} s · traduction {t} s · voix {v} s|Premier son {s} s après le début de votre phrase|Voix prête {s} s après votre pause
Personnalisé|Millisecondes|Modèle vocal|Choisissez les deux langues, appuyez sur Démarrer et autorisez le micro.|Parlez l'une ou l'autre. L'appli reconnaît laquelle.|La traduction est lue. Pour arrêter l'écoute, touchez le micro.
L'autre personne|{name} (vous)|{name} parle|{who} vous attend. Cette personne parle {them}. Vous parlerez {me}.|Appel terminé|Traducteur arrêté
Durée {time}|Avec {name}|Revenir|Personne n'a parlé pendant 5 minutes, l'appel a pris fin.|L'appel a atteint sa limite de sécurité.|Connexion perdue et impossible à rétablir.
{who} parle aussi {lang}. Choisissez une autre langue.|Les deux côtés sont en {lang}. Changez-en un.|Votre micro reste coupé jusqu'à son arrivée.|Activer quand même mon micro|Votre micro est actif, mais personne n'est encore là.|Invitation copiée. Elle contient votre nom, le lien et le code.
Copie impossible. Sélectionnez le lien et copiez-le à la main.|Code copié.|Comment l'utiliser|Langues|Conversation|Transcription|Un délai plus long attend davantage si vous faites des pauses.
Ce que fait l'appli|Vous|L'autre|Traduit avant la fin ? Choisissez « {level} » pour attendre plus.|Passer à « {level} »|Ce passage n'a pas été entendu. Répétez.
`,
de: `
Engine|Läuft gerade|Festgelegt von der startenden Person: {engine}.|Diese Sprache geht nur mit Live-Stimme.|OpenAI spricht nur 13 Sprachen. Gemini mehr.|Gilt ab Ihrem nächsten Satz.|{model} kann kein {lang}. Andere Sprache oder Modell wählen.|Wechsel gerade nicht möglich.
Keine Engine übersetzt dieses Paar. Andere Sprachen wählen.|kein {lang}|Auf {engine} gewechselt, wie bei der anderen Person.|Öffnen Sie den Link in Chrome oder Safari.|Live-Stimme nicht verfügbar. Schrittweise wird genutzt.|Limit der Live-Stimme erreicht. Schrittweise wird genutzt.
Sprache → Text → Übersetzung → Stimme (3 KI-Schritte)|Sprache → übersetzte Sprache (1 KI-Modell, ohne Text)|Erkennen {r} s · Warten auf Satzende {w} s · Übersetzen {t} s · Stimme {v} s|Erster Ton {s} s nach Sprechbeginn|Stimme bereit {s} s nach Sprechende
Eigene|Millisekunden|Sprachmodell|Beide Sprachen wählen, Starten tippen, Mikrofon erlauben.|Sprechen Sie eine der beiden. Die App erkennt sie.|Die Übersetzung läuft. Zum Pausieren aufs Mikro tippen.
Die andere Person|{name} (Sie)|{name} spricht|{who} wartet auf Sie. Spricht {them}. Sie sprechen {me}.|Anruf beendet|Übersetzer gestoppt
Dauer {time}|Mit {name}|Wieder beitreten|5 Minuten sprach niemand, der Anruf endete.|Der Anruf hat sein Sicherheitslimit erreicht.|Verbindung verloren und nicht wiederherstellbar.
{who} spricht auch {lang}. Andere Sprache wählen.|Beide Seiten sind {lang}. Eine ändern.|Ihr Mikro bleibt aus, bis jemand beitritt.|Mein Mikrofon trotzdem einschalten|Ihr Mikro ist an, aber noch ist niemand da.|Einladung kopiert. Mit Ihrem Namen, Link und Code.
Kopieren fehlgeschlagen. Link markieren und selbst kopieren.|Code kopiert.|So nutzen Sie es|Sprachen|Gespräch|Mitschrift|Ein längerer Timer wartet mehr, wenn Sie oft pausieren.
Was die App gerade tut|Sie|Gegenseite|Übersetzt, bevor Sie fertig waren? „{level}“ wartet länger.|Zu „{level}“ wechseln|Dieser Teil war nicht zu hören. Bitte wiederholen.
`,
it: `
Motore|In uso ora|Scelto da chi ha iniziato: {engine}.|Questa lingua funziona solo con la voce dal vivo.|OpenAI parla solo 13 lingue. Gemini di più.|Usato dalla prossima frase.|{model} non gestisce {lang}. Scegli un'altra lingua o modello.|Impossibile cambiare ora.
Nessun motore traduce questa coppia. Scegli altre lingue.|niente {lang}|Passato a {engine}, come l'altra persona.|Apri il link in Chrome o Safari.|Voce dal vivo non disponibile. Si usa il modo a passaggi.|Limite della voce dal vivo raggiunto. Si usa il modo a passaggi.
Voce → testo → testo tradotto → voce (3 passaggi IA)|Voce → voce tradotta (1 modello IA, senza testo)|Riconoscimento {r} s · attesa che finissi {w} s · traduzione {t} s · voce {v} s|Primo suono {s} s dopo che hai iniziato|Voce pronta {s} s dopo che ti sei fermato
Personalizzato|Millisecondi|Modello vocale|Scegli le due lingue, premi Avvia e consenti il microfono.|Parla in una delle due. L'app capisce quale.|Parte la traduzione. Per non ascoltare, tocca il microfono.
L'altra persona|{name} (tu)|{name} parla|{who} ti sta aspettando. Parla {them}. Tu parlerai {me}.|Chiamata terminata|Traduttore fermato
Durata {time}|Con {name}|Rientra|Nessuno ha parlato per 5 minuti: chiamata terminata.|La chiamata ha raggiunto il limite di sicurezza.|Connessione persa e non recuperata.
Anche {who} parla {lang}. Scegli un'altra lingua.|Entrambi i lati sono {lang}. Cambiane uno.|Il microfono resta spento finché non entra.|Accendi comunque il microfono|Il microfono è acceso, ma non è ancora entrato nessuno.|Invito copiato. Contiene nome, link e codice.
Copia non riuscita. Seleziona il link e copialo a mano.|Codice copiato.|Come lo usi|Lingue|Conversazione|Trascrizione|Un tempo più lungo aspetta di più se fai molte pause.
Cosa sta facendo l'app|Tu|L'altro|Tradotto prima che finissi? Scegli «{level}» per aspettare di più.|Passa a «{level}»|Quella parte non si è sentita. Ripeti.
`,
pt: `
Motor|Em uso agora|Definido por quem começou: {engine}.|Este idioma só funciona na voz ao vivo.|A OpenAI fala só 13 idiomas. O Gemini fala mais.|Vale a partir da próxima frase.|{model} não faz {lang}. Escolha outro idioma ou modelo.|Não deu para trocar agora.
Nenhum motor traduz este par. Escolha outros idiomas.|sem {lang}|Mudou para {engine}, igual à outra pessoa.|Abra o link no Chrome ou Safari.|Voz ao vivo indisponível. Usando por etapas.|Limite da voz ao vivo atingido. Usando por etapas.
Fala → texto → texto traduzido → voz (3 etapas de IA)|Fala → fala traduzida (1 modelo de IA, sem texto)|Reconhecer {r} s · confirmar que você terminou {w} s · traduzir {t} s · voz {v} s|Primeiro som {s} s após você começar a falar|Voz pronta {s} s após você parar
Personalizado|Milissegundos|Modelo de fala|Escolha os dois idiomas, toque em Começar e permita o microfone.|Fale em qualquer um dos dois. O app identifica.|A tradução toca. Para parar de ouvir, toque no microfone.
A outra pessoa|{name} (você)|{name} fala|{who} está esperando você. Fala {them}. Você falará {me}.|Chamada encerrada|Tradutor parado
Duração {time}|Com {name}|Voltar à chamada|Ninguém falou por 5 minutos e a chamada encerrou.|A chamada atingiu o limite de segurança.|A conexão caiu e não voltou.
{who} também fala {lang}. Escolha outro idioma.|Os dois lados são {lang}. Troque um.|Seu microfone fica desligado até a pessoa entrar.|Ligar meu microfone mesmo assim|Seu microfone está ligado, mas ninguém entrou ainda.|Convite copiado. Tem seu nome, o link e o código.
Não deu para copiar. Selecione o link e copie à mão.|Código copiado.|Como usar|Idiomas|Conversa|Transcrição|Um tempo maior espera mais se você pausa muito.
O que o app está fazendo|Você|A outra pessoa|Traduziu antes de você terminar? Escolha “{level}” para esperar mais.|Mudar para “{level}”|Essa parte não foi ouvida. Repita.
`,
nl: `
Engine|Nu actief|Ingesteld door wie begon: {engine}.|Deze taal werkt alleen met live stem.|OpenAI spreekt maar 13 talen. Gemini meer.|Geldt vanaf je volgende zin.|{model} kan geen {lang}. Kies een andere taal of model.|Wisselen lukt nu niet.
Geen engine kan dit paar vertalen. Kies andere talen.|geen {lang}|Gewisseld naar {engine}, net als de ander.|Open deze link in Chrome of Safari.|Live stem niet beschikbaar. Stapsgewijs wordt gebruikt.|Limiet van live stem bereikt. Stapsgewijs wordt gebruikt.
Spraak → tekst → vertaling → stem (3 AI-stappen)|Spraak → vertaalde spraak (1 AI-model, zonder tekst)|Herkennen {r} s · wachten tot je klaar was {w} s · vertalen {t} s · stem {v} s|Eerste geluid {s} s nadat je begon|Stem klaar {s} s nadat je stopte
Aangepast|Milliseconden|Spraakmodel|Kies de twee talen, tik Starten en sta de microfoon toe.|Spreek een van beide. De app hoort welke.|De vertaling speelt. Tik op de microfoon om te pauzeren.
De ander|{name} (jij)|{name} spreekt|{who} wacht op je. Spreekt {them}. Jij spreekt {me}.|Gesprek beëindigd|Vertaler gestopt
Gespreksduur {time}|Met {name}|Opnieuw deelnemen|5 minuten sprak niemand, dus het gesprek stopte.|Het gesprek bereikte de veiligheidslimiet.|De verbinding viel weg en kwam niet terug.
{who} spreekt ook {lang}. Kies een andere taal.|Beide kanten zijn {lang}. Wijzig er een.|Je microfoon blijft uit tot de ander er is.|Zet mijn microfoon toch aan|Je microfoon staat aan, maar er is nog niemand.|Uitnodiging gekopieerd. Met je naam, link en code.
Kopiëren mislukt. Selecteer de link en kopieer zelf.|Code gekopieerd.|Zo gebruik je het|Talen|Gesprek|Uitgeschreven tekst|Een langere timer wacht meer als je vaak pauzeert.
Wat de app nu doet|Jij|Ander|Vertaald voor je klaar was? Kies “{level}” om langer te wachten.|Naar “{level}”|Dat stuk is niet gehoord. Zeg het opnieuw.
`,
ru: `
Движок|Сейчас работает|Выбрал тот, кто начал: {engine}.|Этот язык работает только в режиме живого голоса.|OpenAI говорит лишь на 13 языках. Gemini — на большем числе.|Будет использовано со следующей фразы.|{model} не поддерживает {lang}. Выберите другой язык или модель.|Сейчас переключить не удалось.
Ни один движок не переводит эту пару. Выберите другие языки.|нет: {lang}|Переключено на {engine}, как у собеседника.|Откройте ссылку в Chrome или Safari.|Живой голос недоступен. Используется пошаговый режим.|Лимит живого голоса исчерпан. Используется пошаговый режим.
Речь → текст → перевод → голос (3 шага ИИ)|Речь → переведённая речь (1 модель ИИ, без текста)|Распознавание {r} с · ожидание конца фразы {w} с · перевод {t} с · голос {v} с|Первый звук через {s} с после начала речи|Голос готов через {s} с после паузы
Своё|Миллисекунды|Речевая модель|Выберите два языка, нажмите «Начать» и разрешите микрофон.|Говорите на любом из двух. Приложение поймёт.|Звучит перевод. Чтобы не слушать, нажмите микрофон.
Собеседник|{name} (вы)|{name} говорит|{who} ждёт вас. Говорит на {them}. Вы будете на {me}.|Звонок окончен|Переводчик остановлен
Длительность {time}|С {name}|Вернуться|5 минут никто не говорил, звонок завершён.|Звонок достиг предела безопасности.|Связь потеряна и не восстановилась.
{who} тоже говорит на {lang}. Выберите другой язык.|С обеих сторон {lang}. Измените одну.|Ваш микрофон выключен, пока никого нет.|Всё равно включить микрофон|Микрофон включён, но никто ещё не подключился.|Приглашение скопировано: имя, ссылка и код.
Не удалось скопировать. Выделите ссылку и скопируйте вручную.|Код скопирован.|Как пользоваться|Языки|Разговор|Текст разговора|Долгий таймер ждёт дольше, если вы часто делаете паузы.
Что сейчас делает приложение|Вы|Они|Перевод начался раньше, чем вы закончили? Выберите «{level}».|Переключить на «{level}»|Эту часть не было слышно. Повторите.
`,
ja: `
エンジン|使用中|開始した人が設定：{engine}。|この言語はライブ音声のみ対応です。|OpenAIは13言語のみ。Geminiはもっと多く対応。|次の文から反映します。|{model}は{lang}に非対応です。別の言語かモデルを選んでください。|今は切り替えられません。
この組み合わせを翻訳できるエンジンがありません。別の言語を選んでください。|{lang}非対応|相手と同じ{engine}に変更しました。|このリンクはChromeかSafariで開いてください。|ライブ音声は使えません。段階式を使います。|ライブ音声の上限です。段階式を使います。
音声 → 文字 → 翻訳 → 音声（AI 3段階）|音声 → 翻訳音声（AIモデル1つ、文字化なし）|認識 {r}秒・話し終わりの確認 {w}秒・翻訳 {t}秒・音声 {v}秒|話し始めて{s}秒後に最初の音|話し終えて{s}秒後に音声準備完了
カスタム|ミリ秒|音声モデル|2つの言語を選び「開始」を押してマイクを許可します。|どちらの言語で話してもOK。自動で判別します。|翻訳が流れます。聞き取りを止めるにはマイクを押します。
相手|{name}（あなた）|{name}の言語|{who}さんが待っています。相手は{them}、あなたは{me}を話します。|通話終了|翻訳を停止しました
通話時間 {time}|{name}さんと|再参加|5分間発話がなかったため通話を終了しました。|通話が安全上の上限に達しました。|接続が切れ、復旧できませんでした。
{who}さんも{lang}です。別の言語を選んでください。|両方とも{lang}です。片方を変えてください。|相手が参加するまでマイクはオフです。|それでもマイクをオンにする|マイクはオンですが、まだ誰も参加していません。|招待をコピーしました。名前・リンク・コードを含みます。
コピーできません。リンクを選んで手動でコピーしてください。|コードをコピーしました。|使い方|言語|会話|文字起こし|よく間を置く方は長めのタイマーが向いています。
アプリの現在の動作|あなた|相手|話し終える前に翻訳された？「{level}」を選ぶと長く待ちます。|「{level}」に切り替え|その部分は聞こえませんでした。もう一度どうぞ。
`,
ko: `
엔진|지금 사용 중|시작한 사람이 정함: {engine}.|이 언어는 실시간 음성에서만 돼요.|OpenAI는 13개 언어만, Gemini는 더 많아요.|다음 문장부터 적용돼요.|{model}은(는) {lang} 불가. 다른 언어나 모델을 고르세요.|지금은 바꿀 수 없어요.
이 언어 조합을 번역할 엔진이 없어요. 다른 언어를 고르세요.|{lang} 안 됨|상대와 같이 {engine}(으)로 바꿨어요.|이 링크를 Chrome이나 Safari에서 여세요.|실시간 음성을 쓸 수 없어 단계별로 진행해요.|실시간 음성 한도에 도달해 단계별로 진행해요.
말 → 글 → 번역 → 음성 (AI 3단계)|말 → 번역된 말 (AI 모델 1개, 글 단계 없음)|인식 {r}초 · 말 끝 확인 {w}초 · 번역 {t}초 · 음성 {v}초|말을 시작하고 {s}초 뒤 첫 소리|말을 멈추고 {s}초 뒤 음성 준비
직접 설정|밀리초|음성 모델|두 언어를 고르고 시작을 누른 뒤 마이크를 허용하세요.|둘 중 어느 언어로든 말하세요. 앱이 알아내요.|번역이 재생돼요. 듣기를 멈추려면 마이크를 누르세요.
상대방|{name} (나)|{name}의 언어|{who}님이 기다려요. 상대는 {them}, 나는 {me}를 써요.|통화 종료|번역기 중지됨
통화 시간 {time}|{name}님과|다시 참여|5분간 말이 없어 통화가 끝났어요.|통화가 안전 한도에 도달했어요.|연결이 끊겨 복구하지 못했어요.
{who}님도 {lang}을(를) 써요. 다른 언어를 고르세요.|양쪽 모두 {lang}예요. 하나를 바꾸세요.|상대가 들어올 때까지 마이크는 꺼져 있어요.|그래도 내 마이크 켜기|마이크는 켜졌지만 아직 아무도 없어요.|초대를 복사했어요. 이름, 링크, 코드가 들어 있어요.
복사하지 못했어요. 링크를 선택해 직접 복사하세요.|코드를 복사했어요.|사용 방법|언어|대화|받아쓴 글|자주 멈춰 말하면 긴 타이머가 더 기다려요.
앱이 지금 하는 일|나|상대|말이 끝나기 전에 번역됐나요? 더 기다리게 “{level}”을(를) 고르세요.|“{level}”(으)로 바꾸기|그 부분은 안 들렸어요. 다시 말해 주세요.
`,
zh: `
引擎|当前使用|由发起人设定：{engine}。|此语言仅支持实时语音。|OpenAI 只支持13种语言，Gemini 更多。|从下一句开始生效。|{model}不支持{lang}，请换语言或模型。|暂时无法切换。
没有引擎能翻译这一组合，请换语言。|不支持{lang}|已与对方一致，改为{engine}。|请用 Chrome 或 Safari 打开此链接。|实时语音不可用，改用分步处理。|实时语音已达上限，改用分步处理。
语音 → 文字 → 译文 → 语音（3个AI步骤）|语音 → 翻译语音（1个AI模型，无文字步骤）|识别 {r}秒 · 确认你说完 {w}秒 · 翻译 {t}秒 · 语音 {v}秒|你开口后 {s}秒出现第一个声音|你停下后 {s}秒语音就绪
自定义|毫秒|语音模型|选择两种语言，点开始并允许麦克风。|两种语言随便说，应用会自动分辨。|随后播放译文。要暂停聆听，点麦克风。
对方|{name}（你）|{name}的语言|{who}在等你。对方说{them}，你说{me}。|通话已结束|翻译已停止
通话时长 {time}|与{name}|重新加入|5分钟无人说话，通话已结束。|通话已达安全上限。|连接丢失且无法恢复。
{who}也说{lang}，请选另一种语言。|两边都是{lang}，请改一个。|对方加入前你的麦克风保持关闭。|仍然打开我的麦克风|麦克风已开，但还没有人加入。|邀请已复制，含你的名字、链接和代码。
无法复制，请选中链接手动复制。|代码已复制。|使用方式|语言|对话|文字记录|经常停顿的话，长一些的等待时间更合适。
应用正在做什么|你|对方|还没说完就翻译了？选“{level}”可多等一会。|改为“{level}”|那一段没听到，请再说一遍。
`,
tr: `
Motor|Şu an çalışan|Başlatan kişi ayarladı: {engine}.|Bu dil yalnızca canlı seste çalışır.|OpenAI yalnızca 13 dil konuşur. Gemini daha fazlasını.|Sonraki cümlenizden itibaren kullanılır.|{model}, {lang} yapamıyor. Başka dil veya model seçin.|Şu an değiştirilemedi.
Bu dil çiftini çevirebilen motor yok. Başka diller seçin.|{lang} yok|Karşı taraf gibi {engine} olarak değişti.|Bu bağlantıyı Chrome veya Safari'de açın.|Canlı ses kullanılamıyor. Adım adım kullanılıyor.|Canlı ses sınırı doldu. Adım adım kullanılıyor.
Konuşma → metin → çeviri → ses (3 yapay zekâ adımı)|Konuşma → çevrilmiş konuşma (1 model, metin adımı yok)|Tanıma {r} sn · bitirdiğinizden emin olma {w} sn · çeviri {t} sn · ses {v} sn|Konuşmaya başladıktan {s} sn sonra ilk ses|Sustuktan {s} sn sonra ses hazır
Özel|Milisaniye|Konuşma modeli|İki dili seçin, Başlat'a basın ve mikrofona izin verin.|İkisinden biriyle konuşun. Uygulama anlar.|Çeviri çalar. Dinlemeyi durdurmak için mikrofona dokunun.
Karşı taraf|{name} (siz)|{name} konuşuyor|{who} sizi bekliyor. {them} konuşuyor. Siz {me} konuşacaksınız.|Arama bitti|Çevirmen durdu
Arama süresi {time}|{name} ile|Yeniden katıl|5 dakika kimse konuşmadığı için arama bitti.|Arama güvenlik sınırına ulaştı.|Bağlantı koptu ve geri gelmedi.
{who} da {lang} konuşuyor. Farklı dil seçin.|İki taraf da {lang}. Birini değiştirin.|Karşı taraf katılana dek mikrofonunuz kapalı.|Yine de mikrofonumu aç|Mikrofonunuz açık ama henüz kimse katılmadı.|Davet kopyalandı. Adınız, bağlantı ve kod içinde.
Kopyalanamadı. Bağlantıyı seçip elle kopyalayın.|Kod kopyalandı.|Nasıl kullanılır|Diller|Konuşma|Döküm|Sık duraklıyorsanız uzun süre daha çok bekler.
Uygulama şu an ne yapıyor|Siz|Karşı taraf|Bitirmeden mi çevrildi? Daha çok beklemesi için “{level}” seçin.|“{level}” yap|O kısım duyulmadı. Tekrar söyleyin.
`,
id: `
Mesin|Sedang dipakai|Ditetapkan oleh yang memulai: {engine}.|Bahasa ini hanya bisa di suara langsung.|OpenAI hanya 13 bahasa. Gemini lebih banyak.|Dipakai mulai kalimat berikutnya.|{model} tidak bisa {lang}. Pilih bahasa atau model lain.|Belum bisa diganti sekarang.
Tidak ada mesin untuk pasangan ini. Pilih bahasa lain.|tanpa {lang}|Diganti ke {engine}, sama seperti orang lain.|Buka tautan ini di Chrome atau Safari.|Suara langsung tidak tersedia. Memakai cara bertahap.|Batas suara langsung tercapai. Memakai cara bertahap.
Ucapan → teks → terjemahan → suara (3 langkah AI)|Ucapan → ucapan terjemahan (1 model AI, tanpa teks)|Mengenali {r} dtk · memastikan Anda selesai {w} dtk · menerjemahkan {t} dtk · suara {v} dtk|Suara pertama {s} dtk setelah Anda mulai bicara|Suara siap {s} dtk setelah Anda berhenti
Khusus|Milidetik|Model suara|Pilih dua bahasa, tekan Mulai, lalu izinkan mikrofon.|Bicara dengan salah satunya. Aplikasi mengenalinya.|Terjemahan diputar. Untuk jeda, ketuk mikrofon.
Orang lain|{name} (Anda)|{name} berbicara|{who} menunggu Anda. Dia berbicara {them}. Anda berbicara {me}.|Panggilan berakhir|Penerjemah berhenti
Lama panggilan {time}|Dengan {name}|Gabung lagi|5 menit tak ada yang bicara, panggilan berakhir.|Panggilan mencapai batas aman.|Koneksi putus dan tidak pulih.
{who} juga berbicara {lang}. Pilih bahasa lain.|Kedua sisi {lang}. Ganti salah satu.|Mikrofon Anda mati sampai dia bergabung.|Nyalakan mikrofon saya saja|Mikrofon menyala, tetapi belum ada yang bergabung.|Undangan disalin. Berisi nama, tautan, dan kode Anda.
Gagal menyalin. Pilih tautan lalu salin sendiri.|Kode disalin.|Cara pakai|Bahasa|Percakapan|Transkrip|Waktu lebih lama menunggu lebih jika Anda sering jeda.
Yang sedang dilakukan aplikasi|Anda|Mereka|Diterjemahkan sebelum selesai? Pilih “{level}” agar menunggu lebih lama.|Ganti ke “{level}”|Bagian itu tidak terdengar. Ucapkan lagi.
`,
pl: `
Silnik|Teraz działa|Ustawił rozpoczynający: {engine}.|Ten język działa tylko w głosie na żywo.|OpenAI mówi w 13 językach. Gemini w większej liczbie.|Od następnego zdania.|{model} nie obsługuje: {lang}. Wybierz inny język lub model.|Nie udało się teraz zmienić.
Żaden silnik nie tłumaczy tej pary. Wybierz inne języki.|brak: {lang}|Zmieniono na {engine}, jak u rozmówcy.|Otwórz link w Chrome lub Safari.|Głos na żywo niedostępny. Tryb krok po kroku.|Limit głosu na żywo wyczerpany. Tryb krok po kroku.
Mowa → tekst → tłumaczenie → głos (3 kroki AI)|Mowa → przetłumaczona mowa (1 model AI, bez tekstu)|Rozpoznanie {r} s · czekanie na koniec {w} s · tłumaczenie {t} s · głos {v} s|Pierwszy dźwięk {s} s po rozpoczęciu mówienia|Głos gotowy {s} s po zakończeniu
Własne|Milisekundy|Model mowy|Wybierz dwa języki, naciśnij Start i zezwól na mikrofon.|Mów w dowolnym z nich. Aplikacja rozpozna.|Słychać tłumaczenie. Aby przestać słuchać, dotknij mikrofonu.
Druga osoba|{name} (ty)|{name} mówi|{who} czeka na ciebie. Mówi po {them}. Ty po {me}.|Połączenie zakończone|Tłumacz zatrzymany
Czas połączenia {time}|Z: {name}|Dołącz ponownie|Przez 5 minut nikt nie mówił, połączenie zakończono.|Połączenie osiągnęło limit bezpieczeństwa.|Utracono połączenie i nie udało się go odzyskać.
{who} też mówi po {lang}. Wybierz inny język.|Obie strony to {lang}. Zmień jedną.|Mikrofon wyłączony, dopóki nie dołączy.|Mimo to włącz mój mikrofon|Mikrofon włączony, ale nikt jeszcze nie dołączył.|Zaproszenie skopiowane: imię, link i kod.
Nie udało się skopiować. Zaznacz link i skopiuj ręcznie.|Kod skopiowany.|Jak używać|Języki|Rozmowa|Zapis|Dłuższy czas czeka więcej, gdy często robisz pauzy.
Co teraz robi aplikacja|Ty|Oni|Przetłumaczyło przed końcem? Wybierz „{level}”, by czekało dłużej.|Przełącz na „{level}”|Tej części nie było słychać. Powtórz.
`,
bg: `
Двигател|Работи сега|Избран от започналия: {engine}.|Този език работи само с гласа на живо.|OpenAI говори само 13 езика. Gemini — повече.|Важи от следващото изречение.|{model} не може {lang}. Изберете друг език или модел.|Сега не може да се смени.
Никой двигател не превежда тази двойка. Изберете други езици.|без {lang}|Сменено на {engine}, както при другия.|Отворете връзката в Chrome или Safari.|Гласът на живо не е наличен. Ползва се по стъпки.|Лимитът на гласа на живо е достигнат. Ползва се по стъпки.
Реч → текст → превод → глас (3 стъпки с ИИ)|Реч → преведена реч (1 модел, без текст)|Разпознаване {r} с · изчакване да свършите {w} с · превод {t} с · глас {v} с|Първи звук {s} с след като заговорите|Гласът е готов {s} с след паузата
По избор|Милисекунди|Речев модел|Изберете двата езика, натиснете „Старт“ и разрешете микрофона.|Говорете на който и да е. Приложението разпознава.|Преводът се чува. За пауза докоснете микрофона.
Другият|{name} (вие)|{name} говори|{who} ви чака. Говори {them}. Вие ще говорите {me}.|Разговорът приключи|Преводачът спря
Продължителност {time}|С {name}|Върни се|5 минути никой не говори и разговорът приключи.|Разговорът достигна защитния лимит.|Връзката прекъсна и не се възстанови.
{who} също говори {lang}. Изберете друг език.|И двете страни са {lang}. Сменете едната.|Микрофонът ви е изключен, докато не се включат.|Все пак включи микрофона ми|Микрофонът е включен, но още никой няма.|Поканата е копирана: име, връзка и код.
Копирането не успя. Маркирайте връзката и копирайте.|Кодът е копиран.|Как се ползва|Езици|Разговор|Препис|По-дълго време изчаква повече, ако често спирате.
Какво прави приложението|Вие|Те|Преведе преди да свършите? Изберете „{level}“, за да чака повече.|Смени на „{level}“|Тази част не се чу. Повторете.
`,
ca: `
Motor|En ús ara|Triat per qui ha començat: {engine}.|Aquest idioma només funciona amb veu en directe.|OpenAI només parla 13 idiomes. Gemini en parla més.|S'usa a partir de la pròxima frase.|{model} no pot amb {lang}. Tria un altre idioma o model.|Ara no s'ha pogut canviar.
Cap motor pot traduir aquesta parella. Tria altres idiomes.|sense {lang}|Canviat a {engine}, com l'altra persona.|Obre l'enllaç a Chrome o Safari.|Veu en directe no disponible. S'usa per passos.|Límit de veu en directe assolit. S'usa per passos.
Parla → text → traducció → veu (3 passos d'IA)|Parla → parla traduïda (1 model d'IA, sense text)|Reconeixement {r} s · espera que acabis {w} s · traducció {t} s · veu {v} s|Primer so {s} s després de començar a parlar|Veu a punt {s} s després de parar
Personalitzat|Mil·lisegons|Model de parla|Tria els dos idiomes, prem Comença i permet el micròfon.|Parla en qualsevol dels dos. L'app el reconeix.|Sona la traducció. Per deixar d'escoltar, toca el micro.
L'altra persona|{name} (tu)|{name} parla|{who} t'espera. Parla {them}. Tu parlaràs {me}.|Trucada acabada|Traductor aturat
Durada {time}|Amb {name}|Torna-hi|Ningú ha parlat en 5 minuts i la trucada ha acabat.|La trucada ha arribat al límit de seguretat.|S'ha perdut la connexió i no s'ha recuperat.
{who} també parla {lang}. Tria un altre idioma.|Tots dos costats són {lang}. Canvia'n un.|El micro segueix apagat fins que s'uneixi.|Encén el meu micròfon igualment|El micro està encès, però encara no hi ha ningú.|Invitació copiada: nom, enllaç i codi.
No s'ha pogut copiar. Selecciona l'enllaç i copia'l.|Codi copiat.|Com s'usa|Idiomes|Conversa|Transcripció|Un temps més llarg espera més si fas moltes pauses.
Què fa l'app ara|Tu|L'altre|Ha traduït abans que acabessis? Tria «{level}» perquè esperi més.|Canvia a «{level}»|Aquella part no s'ha sentit. Repeteix-ho.
`,
hr: `
Pokretač|Sada radi|Postavio onaj tko je počeo: {engine}.|Ovaj jezik radi samo s glasom uživo.|OpenAI govori samo 13 jezika. Gemini više.|Vrijedi od sljedeće rečenice.|{model} ne može {lang}. Odaberite drugi jezik ili model.|Trenutno se ne može promijeniti.
Nijedan pokretač ne prevodi ovaj par. Odaberite druge jezike.|nema {lang}|Promijenjeno u {engine}, kao kod druge osobe.|Otvorite poveznicu u Chromeu ili Safariju.|Glas uživo nije dostupan. Koristi se korak po korak.|Dosegnuto ograničenje glasa uživo. Koristi se korak po korak.
Govor → tekst → prijevod → glas (3 AI koraka)|Govor → prevedeni govor (1 AI model, bez teksta)|Prepoznavanje {r} s · čekanje da završite {w} s · prijevod {t} s · glas {v} s|Prvi zvuk {s} s nakon početka govora|Glas spreman {s} s nakon stanke
Prilagođeno|Milisekunde|Govorni model|Odaberite dva jezika, pritisnite Pokreni i dopustite mikrofon.|Govorite bilo koji od njih. Aplikacija prepoznaje.|Čuje se prijevod. Za stanku dodirnite mikrofon.
Druga osoba|{name} (vi)|{name} govori|{who} vas čeka. Govori {them}. Vi ćete govoriti {me}.|Poziv završen|Prevoditelj zaustavljen
Trajanje {time}|S: {name}|Vrati se|5 minuta nitko nije govorio pa je poziv završen.|Poziv je dosegao sigurnosnu granicu.|Veza je izgubljena i nije vraćena.
I {who} govori {lang}. Odaberite drugi jezik.|Obje strane su {lang}. Promijenite jednu.|Mikrofon je isključen dok se ne pridruže.|Ipak uključi moj mikrofon|Mikrofon je uključen, ali još nema nikoga.|Pozivnica kopirana: ime, poveznica i kod.
Kopiranje nije uspjelo. Označite poveznicu i kopirajte.|Kod kopiran.|Kako se koristi|Jezici|Razgovor|Prijepis|Dulje vrijeme čeka više ako često zastajete.
Što aplikacija sada radi|Vi|Oni|Prevelo prije nego ste završili? Odaberite „{level}” da čeka dulje.|Prebaci na „{level}”|Taj dio se nije čuo. Ponovite.
`,
cs: `
Jádro|Právě běží|Nastavil ten, kdo začal: {engine}.|Tento jazyk funguje jen se živým hlasem.|OpenAI umí jen 13 jazyků. Gemini víc.|Platí od další věty.|{model} neumí {lang}. Zvolte jiný jazyk nebo model.|Teď nešlo přepnout.
Tuto dvojici žádné jádro nepřeloží. Zvolte jiné jazyky.|bez: {lang}|Přepnuto na {engine}, stejně jako druhý.|Otevřete odkaz v Chrome nebo Safari.|Živý hlas není k dispozici. Používá se po krocích.|Limit živého hlasu vyčerpán. Používá se po krocích.
Řeč → text → překlad → hlas (3 kroky AI)|Řeč → přeložená řeč (1 model AI, bez textu)|Rozpoznání {r} s · čekání, až domluvíte {w} s · překlad {t} s · hlas {v} s|První zvuk {s} s po začátku řeči|Hlas připraven {s} s po domluvení
Vlastní|Milisekundy|Řečový model|Zvolte oba jazyky, stiskněte Spustit a povolte mikrofon.|Mluvte kterýmkoli. Aplikace ho pozná.|Zazní překlad. Poslech zastavíte klepnutím na mikrofon.
Druhá osoba|{name} (vy)|{name} mluví|{who} na vás čeká. Mluví {them}. Vy budete {me}.|Hovor skončil|Překladač zastaven
Délka hovoru {time}|S: {name}|Vrátit se|5 minut nikdo nemluvil, hovor skončil.|Hovor dosáhl bezpečnostního limitu.|Spojení se ztratilo a neobnovilo.
{who} také mluví {lang}. Zvolte jiný jazyk.|Obě strany jsou {lang}. Jednu změňte.|Mikrofon je vypnutý, dokud se nepřipojí.|Přesto zapnout mikrofon|Mikrofon je zapnutý, ale nikdo se nepřipojil.|Pozvánka zkopírována: jméno, odkaz a kód.
Kopírování selhalo. Označte odkaz a zkopírujte ručně.|Kód zkopírován.|Jak to používat|Jazyky|Konverzace|Přepis|Delší čas počká víc, když často děláte pauzy.
Co aplikace právě dělá|Vy|Oni|Přeložilo dřív, než jste domluvili? Zvolte „{level}“.|Přepnout na „{level}“|Tu část nebylo slyšet. Zopakujte.
`,
da: `
Motor|Kører nu|Valgt af den, der startede: {engine}.|Dette sprog virker kun med direkte stemme.|OpenAI taler kun 13 sprog. Gemini flere.|Bruges fra næste sætning.|{model} kan ikke {lang}. Vælg et andet sprog eller model.|Kunne ikke skifte nu.
Ingen motor kan oversætte dette par. Vælg andre sprog.|ikke {lang}|Skiftet til {engine}, som den anden.|Åbn linket i Chrome eller Safari.|Direkte stemme er ikke tilgængelig. Bruger trin for trin.|Grænsen for direkte stemme er nået. Bruger trin for trin.
Tale → tekst → oversættelse → stemme (3 AI-trin)|Tale → oversat tale (1 AI-model, uden tekst)|Genkendelse {r} s · venter på at du er færdig {w} s · oversættelse {t} s · stemme {v} s|Første lyd {s} s efter du begyndte|Stemme klar {s} s efter du stoppede
Brugerdefineret|Millisekunder|Talemodel|Vælg to sprog, tryk Start og tillad mikrofonen.|Tal et af dem. Appen finder ud af hvilket.|Oversættelsen afspilles. Tryk på mikrofonen for pause.
Den anden|{name} (dig)|{name} taler|{who} venter på dig. Taler {them}. Du taler {me}.|Opkald slut|Oversætter stoppet
Opkaldslængde {time}|Med {name}|Deltag igen|Ingen talte i 5 minutter, så opkaldet sluttede.|Opkaldet nåede sikkerhedsgrænsen.|Forbindelsen gik tabt og kom ikke igen.
{who} taler også {lang}. Vælg et andet sprog.|Begge sider er {lang}. Skift én.|Din mikrofon er slukket, til de er her.|Tænd alligevel min mikrofon|Din mikrofon er tændt, men ingen er kommet endnu.|Invitation kopieret med navn, link og kode.
Kunne ikke kopiere. Markér linket og kopiér selv.|Kode kopieret.|Sådan bruges den|Sprog|Samtale|Udskrift|En længere timer venter mere, hvis du holder pauser.
Hvad appen gør nu|Dig|Dem|Oversat før du var færdig? Vælg “{level}”, så den venter længere.|Skift til “{level}”|Den del blev ikke hørt. Sig det igen.
`,
et: `
Mootor|Praegu töös|Määras alustaja: {engine}.|See keel töötab ainult otsehäälega.|OpenAI räägib vaid 13 keelt. Gemini rohkem.|Kasutusel järgmisest lausest.|{model} ei oska keelt {lang}. Valige muu keel või mudel.|Praegu ei saanud vahetada.
Ükski mootor ei tõlgi seda paari. Valige teised keeled.|keelt {lang} pole|Vahetati: {engine}, nagu teisel.|Avage link Chrome'is või Safaris.|Otsehääl pole saadaval. Kasutusel sammhaaval.|Otsehääle limiit täis. Kasutusel sammhaaval.
Kõne → tekst → tõlge → hääl (3 AI sammu)|Kõne → tõlgitud kõne (1 AI mudel, tekstita)|Tuvastus {r} s · lõpu ootamine {w} s · tõlge {t} s · hääl {v} s|Esimene heli {s} s pärast alustamist|Hääl valmis {s} s pärast lõpetamist
Kohandatud|Millisekundid|Kõnemudel|Valige kaks keelt, vajutage Alusta ja lubage mikrofon.|Rääkige ükskõik kummas. Rakendus tunneb ära.|Kõlab tõlge. Kuulamise peatamiseks puudutage mikrofoni.
Teine inimene|{name} (teie)|{name} räägib|{who} ootab teid. Räägib keelt {them}. Teie räägite {me}.|Kõne lõppes|Tõlk peatatud
Kõne kestus {time}|Osales {name}|Liitu uuesti|5 minutit ei räägitud, kõne lõppes.|Kõne jõudis turvapiirini.|Ühendus katkes ega taastunud.
Ka {who} räägib keelt {lang}. Valige muu keel.|Mõlemal pool {lang}. Muutke üht.|Mikrofon on väljas, kuni teine liitub.|Lülita mikrofon siiski sisse|Mikrofon on sees, kuid keegi pole liitunud.|Kutse kopeeritud: nimi, link ja kood.
Kopeerimine ei õnnestunud. Valige link ja kopeerige ise.|Kood kopeeritud.|Kuidas kasutada|Keeled|Vestlus|Ärakiri|Pikem aeg ootab rohkem, kui teete palju pause.
Mida rakendus praegu teeb|Teie|Nemad|Tõlgiti enne lõpetamist? Valige „{level}“, et oodata kauem.|Vaheta: „{level}“|Seda osa polnud kuulda. Öelge uuesti.
`,
fi: `
Moottori|Käytössä nyt|Aloittaja valitsi: {engine}.|Tämä kieli toimii vain live-äänellä.|OpenAI puhuu vain 13 kieltä. Gemini useampaa.|Käytössä seuraavasta lauseesta.|{model} ei osaa: {lang}. Valitse toinen kieli tai malli.|Vaihto ei onnistunut nyt.
Mikään moottori ei käännä tätä paria. Valitse muut kielet.|ei: {lang}|Vaihdettu: {engine}, kuten toisella.|Avaa linkki Chromessa tai Safarissa.|Live-ääni ei ole käytössä. Käytetään vaiheittaista.|Live-äänen raja täynnä. Käytetään vaiheittaista.
Puhe → teksti → käännös → ääni (3 tekoälyvaihetta)|Puhe → käännetty puhe (1 malli, ei tekstiä)|Tunnistus {r} s · lopetuksen odotus {w} s · käännös {t} s · ääni {v} s|Ensimmäinen ääni {s} s puheen alusta|Ääni valmis {s} s lopettamisesta
Oma|Millisekunnit|Puhemalli|Valitse kaksi kieltä, paina Aloita ja salli mikrofoni.|Puhu kumpaa vain. Sovellus tunnistaa.|Käännös kuuluu. Keskeytä napauttamalla mikrofonia.
Toinen osapuoli|{name} (sinä)|{name} puhuu|{who} odottaa sinua. Puhuu: {them}. Sinä puhut: {me}.|Puhelu päättyi|Tulkki pysäytetty
Puhelun kesto {time}|Kanssa: {name}|Liity uudelleen|Kukaan ei puhunut 5 minuuttiin, puhelu päättyi.|Puhelu saavutti turvarajan.|Yhteys katkesi eikä palautunut.
Myös {who} puhuu: {lang}. Valitse toinen kieli.|Molemmat puolet: {lang}. Vaihda toinen.|Mikrofoni on pois, kunnes toinen liittyy.|Laita mikrofoni silti päälle|Mikrofoni on päällä, mutta kukaan ei ole liittynyt.|Kutsu kopioitu: nimi, linkki ja koodi.
Kopiointi ei onnistunut. Valitse linkki ja kopioi itse.|Koodi kopioitu.|Käyttötapa|Kielet|Keskustelu|Tekstivastine|Pidempi aika odottaa enemmän, jos pidät taukoja.
Mitä sovellus tekee nyt|Sinä|He|Käännettiinkö ennen kuin lopetit? Valitse ”{level}”.|Vaihda: ”{level}”|Tuo kohta ei kuulunut. Sano uudelleen.
`,
el: `
Μηχανή|Τρέχει τώρα|Ορίστηκε από όποιον ξεκίνησε: {engine}.|Αυτή η γλώσσα δουλεύει μόνο με ζωντανή φωνή.|Το OpenAI μιλά μόνο 13 γλώσσες. Το Gemini περισσότερες.|Ισχύει από την επόμενη πρόταση.|Το {model} δεν υποστηρίζει {lang}. Διαλέξτε άλλη γλώσσα ή μοντέλο.|Δεν έγινε η αλλαγή τώρα.
Καμία μηχανή δεν μεταφράζει αυτό το ζεύγος. Διαλέξτε άλλες γλώσσες.|χωρίς {lang}|Άλλαξε σε {engine}, όπως ο άλλος.|Ανοίξτε τον σύνδεσμο σε Chrome ή Safari.|Η ζωντανή φωνή δεν είναι διαθέσιμη. Χρήση βήμα βήμα.|Όριο ζωντανής φωνής. Χρήση βήμα βήμα.
Ομιλία → κείμενο → μετάφραση → φωνή (3 βήματα AI)|Ομιλία → μεταφρασμένη ομιλία (1 μοντέλο, χωρίς κείμενο)|Αναγνώριση {r} δ · αναμονή να τελειώσετε {w} δ · μετάφραση {t} δ · φωνή {v} δ|Πρώτος ήχος {s} δ αφού αρχίσατε|Φωνή έτοιμη {s} δ αφού σταματήσατε
Προσαρμογή|Χιλιοστά δευτερολέπτου|Μοντέλο ομιλίας|Διαλέξτε δύο γλώσσες, πατήστε Έναρξη και επιτρέψτε το μικρόφωνο.|Μιλήστε όποια θέλετε. Η εφαρμογή την αναγνωρίζει.|Ακούγεται η μετάφραση. Για παύση πατήστε το μικρόφωνο.
Ο άλλος|{name} (εσείς)|{name}: μιλά|{who}: σας περιμένει. Μιλά {them}. Εσείς {me}.|Η κλήση τελείωσε|Ο μεταφραστής σταμάτησε
Διάρκεια {time}|Με: {name}|Ξαναμπείτε|Κανείς δεν μίλησε για 5 λεπτά και η κλήση τελείωσε.|Η κλήση έφτασε το όριο ασφαλείας.|Η σύνδεση χάθηκε και δεν επανήλθε.
{who}: μιλά επίσης {lang}. Διαλέξτε άλλη γλώσσα.|Και οι δύο πλευρές {lang}. Αλλάξτε τη μία.|Το μικρόφωνο μένει κλειστό ώσπου να συνδεθεί.|Άνοιξε παρ' όλα αυτά το μικρόφωνο|Το μικρόφωνο είναι ανοιχτό, αλλά δεν μπήκε κανείς.|Η πρόσκληση αντιγράφηκε: όνομα, σύνδεσμος, κωδικός.
Η αντιγραφή απέτυχε. Επιλέξτε τον σύνδεσμο και αντιγράψτε.|Ο κωδικός αντιγράφηκε.|Πώς χρησιμοποιείται|Γλώσσες|Συνομιλία|Απομαγνητοφώνηση|Μεγαλύτερος χρόνος περιμένει περισσότερο αν κάνετε παύσεις.
Τι κάνει τώρα η εφαρμογή|Εσείς|Ο άλλος|Μεταφράστηκε πριν τελειώσετε; Διαλέξτε «{level}».|Αλλαγή σε «{level}»|Αυτό το κομμάτι δεν ακούστηκε. Πείτε το ξανά.
`,
hu: `
Motor|Most fut|A kezdeményező állította be: {engine}.|Ez a nyelv csak élő hanggal működik.|Az OpenAI csak 13 nyelven beszél. A Gemini többön.|A következő mondattól érvényes.|{model} nem tudja: {lang}. Válasszon más nyelvet vagy modellt.|Most nem sikerült váltani.
Ezt a párost egyik motor sem fordítja. Válasszon más nyelveket.|nincs: {lang}|Átváltva: {engine}, mint a másiknál.|Nyissa meg a linket Chrome-ban vagy Safariban.|Az élő hang nem elérhető. Lépésenkénti mód.|Az élő hang kerete elfogyott. Lépésenkénti mód.
Beszéd → szöveg → fordítás → hang (3 MI-lépés)|Beszéd → lefordított beszéd (1 modell, szöveg nélkül)|Felismerés {r} mp · várakozás a befejezésre {w} mp · fordítás {t} mp · hang {v} mp|Első hang {s} mp-cel a megszólalás után|Hang kész {s} mp-cel a befejezés után
Egyéni|Ezredmásodperc|Beszédmodell|Válassza ki a két nyelvet, Indítás, majd engedélyezze a mikrofont.|Beszéljen bármelyiken. Az app felismeri.|Elhangzik a fordítás. Szünethez koppintson a mikrofonra.
A másik fél|{name} (Ön)|{name} beszél|{who} várja Önt. Nyelve: {them}. Az Öné: {me}.|A hívás véget ért|A fordító leállt
Hívás hossza {time}|Vele: {name}|Újra csatlakozás|5 percig senki sem beszélt, a hívás véget ért.|A hívás elérte a biztonsági korlátot.|A kapcsolat megszakadt, és nem állt helyre.
{who} is ezt beszéli: {lang}. Válasszon másik nyelvet.|Mindkét oldal: {lang}. Az egyiket cserélje.|A mikrofon ki van kapcsolva, amíg nem csatlakozik.|Mégis kapcsold be a mikrofonom|A mikrofon be van kapcsolva, de még senki nincs itt.|Meghívó másolva: név, link és kód.
Nem sikerült másolni. Jelölje ki a linket, és másolja.|Kód másolva.|Használat módja|Nyelvek|Beszélgetés|Átirat|A hosszabb idő többet vár, ha sok szünetet tart.
Mit csinál most az app|Ön|Ők|Lefordította, mielőtt befejezte? Válassza: „{level}”.|Váltás: „{level}”|Ez a rész nem hallatszott. Mondja újra.
`,
lv: `
Dzinējs|Pašlaik darbojas|Iestatīja sācējs: {engine}.|Šī valoda darbojas tikai ar tiešraides balsi.|OpenAI runā tikai 13 valodās. Gemini vairāk.|Būs no nākamā teikuma.|{model} neprot: {lang}. Izvēlieties citu valodu vai modeli.|Pašlaik neizdevās nomainīt.
Neviens dzinējs netulko šo pāri. Izvēlieties citas valodas.|nav: {lang}|Nomainīts uz {engine}, kā otram.|Atveriet saiti Chrome vai Safari.|Tiešraides balss nav pieejama. Lieto pa soļiem.|Tiešraides balss limits sasniegts. Lieto pa soļiem.
Runa → teksts → tulkojums → balss (3 MI soļi)|Runa → tulkota runa (1 modelis, bez teksta)|Atpazīšana {r} s · gaidīšana, līdz beidzat {w} s · tulkošana {t} s · balss {v} s|Pirmā skaņa {s} s pēc runas sākuma|Balss gatava {s} s pēc apstāšanās
Pielāgots|Milisekundes|Runas modelis|Izvēlieties abas valodas, spiediet Sākt un atļaujiet mikrofonu.|Runājiet jebkurā no tām. Lietotne atpazīs.|Skan tulkojums. Lai neklausītos, pieskarieties mikrofonam.
Otra persona|{name} (jūs)|{name} runā|{who} jūs gaida. Valoda: {them}. Jūsu: {me}.|Zvans beidzies|Tulks apturēts
Zvana ilgums {time}|Ar: {name}|Pievienoties vēlreiz|5 minūtes neviens nerunāja, zvans beidzās.|Zvans sasniedza drošības limitu.|Savienojums zuda un neatjaunojās.
Arī {who} runā: {lang}. Izvēlieties citu valodu.|Abās pusēs {lang}. Nomainiet vienu.|Mikrofons izslēgts, līdz otrs pievienojas.|Tomēr ieslēgt manu mikrofonu|Mikrofons ir ieslēgts, bet neviens nav pievienojies.|Ielūgums nokopēts: vārds, saite un kods.
Neizdevās nokopēt. Iezīmējiet saiti un nokopējiet.|Kods nokopēts.|Kā lietot|Valodas|Saruna|Atšifrējums|Ilgāks laiks vairāk gaida, ja bieži pauzējat.
Ko lietotne dara tagad|Jūs|Viņi|Iztulkoja pirms beidzāt? Izvēlieties “{level}”.|Pārslēgt uz “{level}”|Šo daļu nedzirdēja. Sakiet vēlreiz.
`,
lt: `
Variklis|Dabar veikia|Nustatė pradėjęs: {engine}.|Ši kalba veikia tik tiesioginiu balsu.|OpenAI kalba tik 13 kalbų. Gemini daugiau.|Bus naudojama nuo kito sakinio.|{model} nemoka: {lang}. Pasirinkite kitą kalbą ar modelį.|Dabar nepavyko pakeisti.
Joks variklis neverčia šios poros. Pasirinkite kitas kalbas.|nėra: {lang}|Pakeista į {engine}, kaip kito žmogaus.|Atverkite nuorodą Chrome arba Safari.|Tiesioginis balsas nepasiekiamas. Naudojama žingsniais.|Pasiekta tiesioginio balso riba. Naudojama žingsniais.
Kalba → tekstas → vertimas → balsas (3 DI žingsniai)|Kalba → išversta kalba (1 modelis, be teksto)|Atpažinimas {r} s · laukimas, kol baigsite {w} s · vertimas {t} s · balsas {v} s|Pirmas garsas po {s} s nuo kalbos pradžios|Balsas paruoštas po {s} s nuo pabaigos
Pasirinktinis|Milisekundės|Kalbos modelis|Pasirinkite dvi kalbas, spauskite Pradėti ir leiskite mikrofoną.|Kalbėkite bet kuria iš jų. Programa atpažins.|Skamba vertimas. Norėdami nebeklausyti, palieskite mikrofoną.
Kitas žmogus|{name} (jūs)|{name} kalba|{who} jūsų laukia. Kalba: {them}. Jūsų: {me}.|Skambutis baigtas|Vertėjas sustabdytas
Trukmė {time}|Su: {name}|Prisijungti vėl|5 minutes niekas nekalbėjo, skambutis baigėsi.|Skambutis pasiekė saugos ribą.|Ryšys nutrūko ir neatsikūrė.
{who} irgi kalba: {lang}. Pasirinkite kitą kalbą.|Abi pusės: {lang}. Pakeiskite vieną.|Mikrofonas išjungtas, kol kitas neprisijungs.|Vis tiek įjungti mano mikrofoną|Mikrofonas įjungtas, bet dar niekas neprisijungė.|Kvietimas nukopijuotas: vardas, nuoroda ir kodas.
Nepavyko nukopijuoti. Pažymėkite nuorodą ir nukopijuokite.|Kodas nukopijuotas.|Kaip naudoti|Kalbos|Pokalbis|Nuorašas|Ilgesnis laikas daugiau laukia, jei dažnai darote pauzes.
Ką programa daro dabar|Jūs|Jie|Išvertė jums nebaigus? Pasirinkite „{level}“.|Perjungti į „{level}“|Tos dalies nesigirdėjo. Pakartokite.
`,
ms: `
Enjin|Sedang digunakan|Ditetapkan oleh yang memulakan: {engine}.|Bahasa ini hanya berfungsi dengan suara langsung.|OpenAI hanya 13 bahasa. Gemini lebih banyak.|Digunakan mulai ayat seterusnya.|{model} tidak boleh {lang}. Pilih bahasa atau model lain.|Tidak dapat tukar sekarang.
Tiada enjin boleh terjemah pasangan ini. Pilih bahasa lain.|tiada {lang}|Ditukar ke {engine}, sama seperti orang lain.|Buka pautan ini dalam Chrome atau Safari.|Suara langsung tiada. Menggunakan cara berperingkat.|Had suara langsung dicapai. Menggunakan cara berperingkat.
Pertuturan → teks → terjemahan → suara (3 langkah AI)|Pertuturan → pertuturan terjemahan (1 model AI, tanpa teks)|Mengecam {r} s · memastikan anda selesai {w} s · terjemah {t} s · suara {v} s|Bunyi pertama {s} s selepas anda mula|Suara sedia {s} s selepas anda berhenti
Tersuai|Milisaat|Model pertuturan|Pilih dua bahasa, tekan Mula dan benarkan mikrofon.|Cakap salah satu. Aplikasi akan kenal pasti.|Terjemahan dimainkan. Untuk berhenti dengar, ketik mikrofon.
Orang lain|{name} (anda)|{name} bercakap|{who} menunggu anda. Dia cakap {them}. Anda cakap {me}.|Panggilan tamat|Penterjemah dihentikan
Tempoh {time}|Dengan {name}|Sertai semula|5 minit tiada siapa bercakap, panggilan tamat.|Panggilan mencapai had keselamatan.|Sambungan hilang dan tidak pulih.
{who} juga cakap {lang}. Pilih bahasa lain.|Kedua-dua pihak {lang}. Tukar satu.|Mikrofon anda mati sehingga mereka sertai.|Hidupkan juga mikrofon saya|Mikrofon hidup, tetapi belum ada sesiapa.|Jemputan disalin: nama, pautan dan kod anda.
Gagal menyalin. Pilih pautan dan salin sendiri.|Kod disalin.|Cara guna|Bahasa|Perbualan|Transkrip|Masa lebih panjang menunggu lagi jika anda kerap berhenti.
Apa yang aplikasi buat|Anda|Mereka|Diterjemah sebelum habis? Pilih “{level}” supaya tunggu lebih lama.|Tukar ke “{level}”|Bahagian itu tidak didengar. Sebut lagi.
`,
no: `
Motor|Kjører nå|Valgt av den som startet: {engine}.|Dette språket virker bare med direkte stemme.|OpenAI snakker bare 13 språk. Gemini flere.|Brukes fra neste setning.|{model} kan ikke {lang}. Velg annet språk eller modell.|Fikk ikke byttet nå.
Ingen motor kan oversette dette paret. Velg andre språk.|ikke {lang}|Byttet til {engine}, som den andre.|Åpne lenken i Chrome eller Safari.|Direkte stemme er ikke tilgjengelig. Bruker trinn for trinn.|Grensen for direkte stemme er nådd. Bruker trinn for trinn.
Tale → tekst → oversettelse → stemme (3 KI-trinn)|Tale → oversatt tale (1 KI-modell, uten tekst)|Gjenkjenning {r} s · venter til du er ferdig {w} s · oversettelse {t} s · stemme {v} s|Første lyd {s} s etter at du begynte|Stemmen klar {s} s etter at du stoppet
Egendefinert|Millisekunder|Talemodell|Velg to språk, trykk Start og tillat mikrofonen.|Snakk et av dem. Appen skjønner hvilket.|Oversettelsen spilles av. Trykk på mikrofonen for pause.
Den andre|{name} (deg)|{name} snakker|{who} venter på deg. Snakker {them}. Du snakker {me}.|Samtalen er slutt|Oversetteren stoppet
Samtaletid {time}|Med {name}|Bli med igjen|Ingen snakket på 5 minutter, så samtalen tok slutt.|Samtalen nådde sikkerhetsgrensen.|Forbindelsen gikk tapt og kom ikke tilbake.
{who} snakker også {lang}. Velg et annet språk.|Begge sider er {lang}. Bytt ett.|Mikrofonen er av til de blir med.|Slå på mikrofonen likevel|Mikrofonen er på, men ingen har kommet ennå.|Invitasjonen er kopiert med navn, lenke og kode.
Kunne ikke kopiere. Merk lenken og kopier selv.|Koden er kopiert.|Slik bruker du den|Språk|Samtale|Utskrift|En lengre tid venter mer hvis du tar mange pauser.
Hva appen gjør nå|Deg|Dem|Oversatt før du var ferdig? Velg «{level}» så den venter lenger.|Bytt til «{level}»|Den delen ble ikke hørt. Si det igjen.
`,
ro: `
Motor|Rulează acum|Stabilit de cine a început: {engine}.|Această limbă merge doar cu voce în direct.|OpenAI vorbește doar 13 limbi. Gemini mai multe.|Se aplică de la următoarea propoziție.|{model} nu poate {lang}. Alegeți altă limbă sau model.|Nu s-a putut schimba acum.
Niciun motor nu traduce această pereche. Alegeți alte limbi.|fără {lang}|Schimbat la {engine}, ca la cealaltă persoană.|Deschideți linkul în Chrome sau Safari.|Vocea în direct nu e disponibilă. Se folosește pe pași.|Limita vocii în direct atinsă. Se folosește pe pași.
Vorbire → text → traducere → voce (3 pași AI)|Vorbire → vorbire tradusă (1 model AI, fără text)|Recunoaștere {r} s · așteptare să terminați {w} s · traducere {t} s · voce {v} s|Primul sunet la {s} s după ce ați început|Voce gata la {s} s după ce v-ați oprit
Personalizat|Milisecunde|Model de vorbire|Alegeți cele două limbi, apăsați Pornește și permiteți microfonul.|Vorbiți în oricare. Aplicația își dă seama.|Se aude traducerea. Pentru pauză atingeți microfonul.
Cealaltă persoană|{name} (dvs.)|{name} vorbește|{who} vă așteaptă. Vorbește {them}. Dvs. veți vorbi {me}.|Apel încheiat|Traducător oprit
Durata {time}|Cu {name}|Reintră|Nimeni nu a vorbit 5 minute, apelul s-a încheiat.|Apelul a atins limita de siguranță.|Conexiunea s-a pierdut și nu a revenit.
Și {who} vorbește {lang}. Alegeți altă limbă.|Ambele părți sunt {lang}. Schimbați una.|Microfonul rămâne oprit până intră.|Pornește totuși microfonul|Microfonul e pornit, dar nu a intrat nimeni încă.|Invitație copiată: nume, link și cod.
Nu s-a putut copia. Selectați linkul și copiați-l.|Cod copiat.|Cum se folosește|Limbi|Conversație|Transcriere|Un timp mai lung așteaptă mai mult dacă faceți pauze.
Ce face aplicația acum|Dvs.|Ei|S-a tradus înainte să terminați? Alegeți „{level}”.|Treceți la „{level}”|Partea aceea nu s-a auzit. Repetați.
`,
sk: `
Jadro|Práve beží|Nastavil ten, kto začal: {engine}.|Tento jazyk funguje len so živým hlasom.|OpenAI vie len 13 jazykov. Gemini viac.|Platí od ďalšej vety.|{model} nevie {lang}. Zvoľte iný jazyk alebo model.|Teraz sa nedalo prepnúť.
Túto dvojicu žiadne jadro nepreloží. Zvoľte iné jazyky.|bez: {lang}|Prepnuté na {engine}, rovnako ako druhý.|Otvorte odkaz v Chrome alebo Safari.|Živý hlas nie je dostupný. Používa sa po krokoch.|Limit živého hlasu vyčerpaný. Používa sa po krokoch.
Reč → text → preklad → hlas (3 kroky AI)|Reč → preložená reč (1 model AI, bez textu)|Rozpoznanie {r} s · čakanie, kým dohovoríte {w} s · preklad {t} s · hlas {v} s|Prvý zvuk {s} s po začiatku reči|Hlas pripravený {s} s po dohovorení
Vlastné|Milisekundy|Rečový model|Zvoľte oba jazyky, stlačte Spustiť a povoľte mikrofón.|Hovorte ktorýmkoľvek. Aplikácia ho spozná.|Zaznie preklad. Počúvanie zastavíte ťuknutím na mikrofón.
Druhá osoba|{name} (vy)|{name} hovorí|{who} na vás čaká. Hovorí {them}. Vy budete {me}.|Hovor sa skončil|Prekladač zastavený
Dĺžka hovoru {time}|S: {name}|Vrátiť sa|5 minút nikto nehovoril, hovor sa skončil.|Hovor dosiahol bezpečnostný limit.|Spojenie sa stratilo a neobnovilo.
{who} tiež hovorí {lang}. Zvoľte iný jazyk.|Obe strany sú {lang}. Jednu zmeňte.|Mikrofón je vypnutý, kým sa nepripojí.|Aj tak zapnúť mikrofón|Mikrofón je zapnutý, ale nikto sa nepripojil.|Pozvánka skopírovaná: meno, odkaz a kód.
Kopírovanie zlyhalo. Označte odkaz a skopírujte ručne.|Kód skopírovaný.|Ako to používať|Jazyky|Konverzácia|Prepis|Dlhší čas počká viac, ak často robíte pauzy.
Čo aplikácia práve robí|Vy|Oni|Preložilo skôr, než ste dohovorili? Zvoľte „{level}“.|Prepnúť na „{level}“|Tú časť nebolo počuť. Zopakujte.
`,
sl: `
Pogon|Trenutno deluje|Nastavil tisti, ki je začel: {engine}.|Ta jezik deluje le z glasom v živo.|OpenAI govori le 13 jezikov. Gemini več.|Velja od naslednjega stavka.|{model} ne zmore: {lang}. Izberite drug jezik ali model.|Zdaj ni bilo mogoče zamenjati.
Noben pogon ne prevaja tega para. Izberite druga jezika.|brez: {lang}|Zamenjano na {engine}, kot pri drugem.|Povezavo odprite v Chromu ali Safariju.|Glas v živo ni na voljo. Uporablja se po korakih.|Dosežena omejitev glasu v živo. Uporablja se po korakih.
Govor → besedilo → prevod → glas (3 koraki UI)|Govor → preveden govor (1 model, brez besedila)|Prepoznava {r} s · čakanje, da končate {w} s · prevod {t} s · glas {v} s|Prvi zvok {s} s po začetku govora|Glas pripravljen {s} s po premoru
Po meri|Milisekunde|Govorni model|Izberite oba jezika, pritisnite Začni in dovolite mikrofon.|Govorite kateregakoli. Aplikacija ga prepozna.|Predvaja se prevod. Za premor tapnite mikrofon.
Druga oseba|{name} (vi)|{name} govori|{who} vas čaka. Govori {them}. Vi boste {me}.|Klic končan|Prevajalnik ustavljen
Trajanje {time}|Z: {name}|Vrni se|5 minut ni nihče govoril, klic se je končal.|Klic je dosegel varnostno omejitev.|Povezava je bila izgubljena in ni obnovljena.
Tudi {who} govori {lang}. Izberite drug jezik.|Obe strani sta {lang}. Eno spremenite.|Mikrofon je izklopljen, dokler se ne pridruži.|Vseeno vklopi moj mikrofon|Mikrofon je vklopljen, a še ni nikogar.|Povabilo kopirano: ime, povezava in koda.
Kopiranje ni uspelo. Izberite povezavo in kopirajte.|Koda kopirana.|Kako uporabljati|Jeziki|Pogovor|Prepis|Daljši čas počaka več, če pogosto delate premore.
Kaj aplikacija zdaj dela|Vi|Oni|Prevedlo, preden ste končali? Izberite „{level}“.|Preklopi na „{level}“|Tega dela ni bilo slišati. Ponovite.
`,
sv: `
Motor|Körs nu|Valdes av den som startade: {engine}.|Det här språket fungerar bara med direktröst.|OpenAI talar bara 13 språk. Gemini fler.|Används från nästa mening.|{model} klarar inte {lang}. Välj annat språk eller modell.|Kunde inte byta just nu.
Ingen motor kan översätta det här paret. Välj andra språk.|ej {lang}|Bytt till {engine}, som den andra.|Öppna länken i Chrome eller Safari.|Direktröst är inte tillgänglig. Kör steg för steg.|Gränsen för direktröst är nådd. Kör steg för steg.
Tal → text → översättning → röst (3 AI-steg)|Tal → översatt tal (1 AI-modell, ingen text)|Igenkänning {r} s · väntar tills du är klar {w} s · översättning {t} s · röst {v} s|Första ljudet {s} s efter att du började|Rösten klar {s} s efter att du slutade
Egen|Millisekunder|Talmodell|Välj två språk, tryck Starta och tillåt mikrofonen.|Tala något av dem. Appen känner av vilket.|Översättningen spelas. Tryck på mikrofonen för paus.
Den andra|{name} (du)|{name} talar|{who} väntar på dig. Talar {them}. Du talar {me}.|Samtalet avslutat|Tolken stoppad
Samtalstid {time}|Med {name}|Gå med igen|Ingen talade på 5 minuter, så samtalet avslutades.|Samtalet nådde säkerhetsgränsen.|Anslutningen bröts och kom inte tillbaka.
{who} talar också {lang}. Välj ett annat språk.|Båda sidor är {lang}. Byt ett.|Din mikrofon är av tills de går med.|Slå på mikrofonen ändå|Mikrofonen är på, men ingen har kommit än.|Inbjudan kopierad med namn, länk och kod.
Kunde inte kopiera. Markera länken och kopiera själv.|Koden kopierad.|Så använder du den|Språk|Samtal|Utskrift|En längre tid väntar mer om du pausar ofta.
Vad appen gör nu|Du|De|Översatt innan du var klar? Välj ”{level}” så väntar den längre.|Byt till ”{level}”|Den delen hördes inte. Säg det igen.
`,
tl: `
Engine|Gumagana ngayon|Itinakda ng nagsimula: {engine}.|Sa live voice lang gumagana ang wikang ito.|13 wika lang ang OpenAI. Mas marami ang Gemini.|Gagamitin mula sa susunod na pangungusap.|Hindi kaya ng {model} ang {lang}. Pumili ng ibang wika o model.|Hindi mapalitan ngayon.
Walang engine na makapagsasalin ng pares na ito. Pumili ng iba.|walang {lang}|Pinalitan sa {engine}, gaya ng kausap.|Buksan ang link sa Chrome o Safari.|Walang live voice. Gamit ang hakbang-hakbang.|Naabot ang limitasyon ng live voice. Gamit ang hakbang-hakbang.
Salita → teksto → salin → boses (3 hakbang ng AI)|Salita → isinaling salita (1 AI model, walang teksto)|Pagkilala {r} s · paghintay na matapos ka {w} s · pagsalin {t} s · boses {v} s|Unang tunog {s} s matapos kang magsimula|Handa ang boses {s} s matapos kang tumigil
Sarili|Millisecond|Model ng pagsasalita|Pumili ng dalawang wika, pindutin ang Simulan at payagan ang mikropono.|Magsalita sa alinman. Malalaman ng app.|Tutugtog ang salin. Para huminto sa pakikinig, i-tap ang mic.
Ang kausap|{name} (ikaw)|{name} ay nagsasalita|Hinihintay ka ni {who}. {them} ang wika niya. {me} ang sa iyo.|Tapos na ang tawag|Huminto ang tagasalin
Haba ng tawag {time}|Kasama si {name}|Sumali ulit|5 minutong walang nagsalita kaya natapos ang tawag.|Naabot ng tawag ang limitasyong pangkaligtasan.|Nawala ang koneksyon at hindi naibalik.
{lang} din ang wika ni {who}. Pumili ng iba.|{lang} ang magkabilang panig. Palitan ang isa.|Nakapatay ang mic mo hanggang sumali sila.|Buksan pa rin ang mikropono ko|Bukas ang mic mo, pero wala pang sumasali.|Nakopya ang imbitasyon: pangalan, link at code.
Hindi nakopya. Piliin ang link at kopyahin mismo.|Nakopya ang code.|Paano gamitin|Mga wika|Usapan|Transcript|Mas mahabang oras ang naghihintay kung madalas kang tumigil.
Ginagawa ng app ngayon|Ikaw|Sila|Isinalin bago ka natapos? Piliin ang “{level}” para maghintay pa.|Lumipat sa “{level}”|Hindi narinig ang bahaging iyon. Ulitin.
`,
uk: `
Рушій|Зараз працює|Встановив той, хто почав: {engine}.|Ця мова працює лише з живим голосом.|OpenAI говорить лише 13 мовами. Gemini — більшою кількістю.|Діятиме з наступного речення.|{model} не вміє {lang}. Оберіть іншу мову або модель.|Зараз не вдалося змінити.
Жоден рушій не перекладає цю пару. Оберіть інші мови.|немає: {lang}|Змінено на {engine}, як у співрозмовника.|Відкрийте посилання в Chrome або Safari.|Живий голос недоступний. Працює покроковий режим.|Ліміт живого голосу вичерпано. Працює покроковий режим.
Мовлення → текст → переклад → голос (3 кроки ШІ)|Мовлення → перекладене мовлення (1 модель, без тексту)|Розпізнавання {r} с · очікування кінця {w} с · переклад {t} с · голос {v} с|Перший звук через {s} с після початку мовлення|Голос готовий через {s} с після паузи
Власне|Мілісекунди|Мовна модель|Оберіть дві мови, натисніть «Почати» й дозвольте мікрофон.|Говоріть будь-якою з них. Застосунок зрозуміє.|Звучить переклад. Щоб не слухати, торкніться мікрофона.
Співрозмовник|{name} (ви)|{name} говорить|{who} чекає на вас. Говорить {them}. Ви говоритимете {me}.|Дзвінок завершено|Перекладач зупинено
Тривалість {time}|З {name}|Повернутися|5 хвилин ніхто не говорив, дзвінок завершено.|Дзвінок досяг межі безпеки.|Зв'язок втрачено й не відновлено.
{who} теж говорить {lang}. Оберіть іншу мову.|З обох боків {lang}. Змініть одну.|Ваш мікрофон вимкнено, доки ніхто не приєднався.|Усе одно увімкнути мікрофон|Мікрофон увімкнено, але ще ніхто не приєднався.|Запрошення скопійовано: ім'я, посилання й код.
Не вдалося скопіювати. Виділіть посилання й скопіюйте.|Код скопійовано.|Як користуватися|Мови|Розмова|Запис тексту|Довший таймер чекає більше, якщо ви часто робите паузи.
Що зараз робить застосунок|Ви|Вони|Переклало до того, як ви закінчили? Оберіть «{level}».|Перейти на «{level}»|Цю частину не було чути. Повторіть.
`,
vi: `
Bộ máy|Đang chạy|Người bắt đầu đã chọn: {engine}.|Ngôn ngữ này chỉ dùng được với giọng trực tiếp.|OpenAI chỉ nói 13 thứ tiếng. Gemini nhiều hơn.|Áp dụng từ câu tiếp theo.|{model} không hỗ trợ {lang}. Chọn ngôn ngữ hoặc mô hình khác.|Chưa đổi được lúc này.
Không bộ máy nào dịch được cặp này. Chọn ngôn ngữ khác.|không có {lang}|Đã đổi sang {engine}, giống người kia.|Mở liên kết bằng Chrome hoặc Safari.|Không có giọng trực tiếp. Đang dùng từng bước.|Đã hết hạn mức giọng trực tiếp. Đang dùng từng bước.
Giọng → chữ → bản dịch → giọng (3 bước AI)|Giọng → giọng đã dịch (1 mô hình AI, không qua chữ)|Nhận dạng {r} giây · chờ bạn nói xong {w} giây · dịch {t} giây · giọng {v} giây|Âm đầu tiên sau {s} giây kể từ khi bạn nói|Giọng sẵn sàng sau {s} giây kể từ khi bạn ngừng
Tùy chỉnh|Mili giây|Mô hình giọng nói|Chọn hai ngôn ngữ, bấm Bắt đầu và cho phép micrô.|Nói tiếng nào cũng được. Ứng dụng tự nhận ra.|Bản dịch được phát. Muốn ngừng nghe, chạm mic.
Người kia|{name} (bạn)|{name} nói|{who} đang chờ bạn. Họ nói {them}. Bạn sẽ nói {me}.|Cuộc gọi đã kết thúc|Trình dịch đã dừng
Thời lượng {time}|Với {name}|Vào lại|Không ai nói trong 5 phút nên cuộc gọi kết thúc.|Cuộc gọi đã đạt giới hạn an toàn.|Mất kết nối và không khôi phục được.
{who} cũng nói {lang}. Chọn ngôn ngữ khác.|Cả hai bên đều là {lang}. Đổi một bên.|Mic của bạn tắt cho đến khi họ vào.|Vẫn bật micrô của tôi|Mic đang bật nhưng chưa ai vào.|Đã sao chép lời mời gồm tên, liên kết và mã.
Không sao chép được. Hãy chọn liên kết và tự sao chép.|Đã sao chép mã.|Cách dùng|Ngôn ngữ|Trò chuyện|Bản ghi chữ|Nếu hay ngừng, thời gian chờ dài hơn sẽ hợp hơn.
Ứng dụng đang làm gì|Bạn|Họ|Dịch trước khi bạn nói xong? Chọn “{level}” để chờ lâu hơn.|Đổi sang “{level}”|Đoạn đó không nghe được. Hãy nói lại.
`,
};
