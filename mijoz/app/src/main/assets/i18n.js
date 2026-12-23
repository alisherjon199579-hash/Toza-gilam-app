/* Tillar: uz (asosiy matn), uzc (kirill - avtomatik o'giriladi), ru, en.
   Sahifadagi matnlar o'zbekcha yoziladi; bu fayl ularni ekranda almashtiradi.
   data-notr belgisi bor joy (mijoz yozgan matn) tarjima qilinmaydi. */
(function(){
'use strict';
const D={ // o'zbekcha: [ruscha, inglizcha]
"Dostavchi sizga kelmoqda":["Курьер едет к вам","The courier is on the way to you"],
"Dostavchi yo'lda":["Курьер в пути","The courier is on the way"],
"📍 Dostavchi qayerda":["📍 Где курьер","📍 Where is the courier"],
"Dostavchi qayerda":["Где курьер","Where is the courier"],
"Dostavchi hozir xaritada ko'rinmayapti. Birozdan keyin qayta oching.":["Курьер сейчас не виден на карте. Откройте позже.","The courier is not visible on the map right now. Try again soon."],
"Xarita yuklanmadi. Internetni tekshiring.":["Карта не загрузилась. Проверьте интернет.","Map failed to load. Check your internet."],
"📍 Xaritadan joyni belgilash":["📍 Отметить место на карте","📍 Pick location on map"],
"✓ Joylashuv belgilandi":["✓ Место отмечено","✓ Location set"],
"Joylashuv belgilandi":["Место отмечено","Location set"],
"Joylashuvni tanlang":["Выберите место","Choose location"],
"Xaritani suring: pin uyingizga to'g'ri kelsin. Kattalashtirsangiz aniqroq bo'ladi.":["Двигайте карту: булавка должна указывать на ваш дом. Приблизьте для точности.","Move the map so the pin is on your home. Zoom in for accuracy."],
"Shu joyni tasdiqlash":["Подтвердить это место","Confirm this location"],
"Xarita yuklanmadi. Internetni tekshiring yoki manzilni yozing.":["Карта не загрузилась. Проверьте интернет или напишите адрес.","Map failed to load. Check internet or type the address."],
"Joylashuv aniqlanmadi. Xaritani o'zingiz suring.":["Местоположение не определено. Сдвиньте карту сами.","Location not found. Move the map yourself."],
"Orqaga":["Назад","Back"],
"Gilamingiz rasmi yuklanmoqda...":["Фото вашего ковра загружается...","Loading your carpet photo..."],
"Tayyor gilamingiz rasmi. Kattalashtirish uchun bosing.":["Фото вашего готового ковра. Нажмите, чтобы увеличить.","Photo of your finished carpet. Tap to enlarge."],
"Qayta buyurtma":["Повторить заказ","Reorder"],
"Oldingi buyurtma savatga qo'yildi":["Прошлый заказ добавлен в корзину","Previous order added to the cart"],
"Xizmatlar o'zgargan. Qaytadan tanlang.":["Услуги изменились. Выберите заново.","Services have changed. Please choose again."],
"Yetkazish vaqtini tasdiqlang":["Подтвердите время доставки","Confirm delivery time"],
"Gilamingiz tayyor. Qaysi kuni uyda bo'lasiz?":["Ваш ковёр готов. В какой день вы будете дома?","Your carpet is ready. Which day will you be home?"],
"Vaqtni o'zgartirish":["Изменить время","Change time"],
"Kun va vaqtni tanlang":["Выберите день и время","Select day and time"],
"Rahmat! Yetkazish vaqti tasdiqlandi":["Спасибо! Время доставки подтверждено","Thank you! Delivery time confirmed"],
"Yuborib bo'lmadi. Internetni tekshiring":["Не удалось отправить. Проверьте интернет","Could not send. Check your internet"],
"Eng yuqori darajadasiz!":["У вас самый высокий уровень!","You are at the highest level!"],
"Jinsingiz":["Ваш пол","Your gender"],
"Ayol":["Женщина","Female"],
"Erkak":["Мужчина","Male"],
"Jinsingizni tanlang":["Выберите пол","Select your gender"],
"Bayram sovg'alarini to'g'ri yuborish uchun. Xato tanlasangiz, bir kun ichida tuzatish mumkin.":["Чтобы мы правильно присылали праздничные подарки. Если ошиблись, можно исправить в течение суток.","So we can send holiday gifts correctly. If you chose wrong, you can fix it within a day."],
"Saqlandi":["Сохранено","Saved"],
"Tug'ilgan kuningiz":["Ваш день рождения","Your birthday"],
"Sanani saqlash":["Сохранить дату","Save date"],
"Tug'ilgan kuningizda sizga bonus sovg'a qilamiz. Sana bir marta yoziladi (xato yozsangiz, bir kun ichida tuzatish mumkin).":["В день рождения мы подарим вам бонус. Дата вводится один раз (если ошиблись, можно исправить в течение суток).","We will give you a bonus on your birthday. The date is entered once (if you made a mistake, you can fix it within a day)."],
"Tug'ilgan kunni tanlang":["Выберите день рождения","Choose your birthday"],
"Saqlandi. Tug'ilgan kuningizda bonus beramiz":["Сохранено. В день рождения вы получите бонус","Saved. You will get a bonus on your birthday"],
"Gilam yuvish xizmati":["Служба стирки ковров","Carpet washing service"],
"oza Gilam":["oza Gilam","oza Gilam"],
"★ Professional gilam yuvish":["★ Профессиональная стирка ковров","★ Professional carpet washing"],
"Gilamingizni bizga ishonib topshiring!":["Доверьте нам свой ковёр!","Trust us with your carpet!"],
"Bepul xizmat":["Бесплатная услуга","Free service"],
"Uyingizdan olib ketamiz va keltiramiz":["Заберём из дома и привезём обратно","We pick up and deliver to your door"],
"Har kuni 08:00–21:00":["Ежедневно 08:00–21:00","Daily 08:00–21:00"],
"Buyurtmangiz 6–7 kunda tayyor":["Заказ готов за 6–7 дней","Your order is ready in 6–7 days"],
"✓ Toza":["✓ Чисто","✓ Clean"],"⚡ Tez":["⚡ Быстро","⚡ Fast"],"❧ Xavfsiz":["❧ Безопасно","❧ Safe"],
"Buyurtma berish →":["Заказать →","Order now →"],
"Buyurtma berish":["Заказать","Order now"],
"Buyurtma":["Заказ","Order"],"berish":["услуги","now"],
"Xizmatlar":["Услуги","Services"],"Narxlar":["Цены","Prices"],"Aksiyalar":["Акции","Deals"],
"Yangi yil aksiyasi!":["Новогодняя акция!","New Year sale!"],
"10–30% chegirma":["Скидка 10–30%","10–30% off"],
"Barcha xizmatlarimizda!":["На все наши услуги!","On all our services!"],
"Batafsil →":["Подробнее →","Details →"],
"Bizning xizmatlar":["Наши услуги","Our services"],
"Barchasini ko'rish →":["Смотреть все →","See all →"],
"Gilam yuvish":["Стирка ковров","Carpet washing"],
"Ko'rpacha yuvish":["Стирка курпачи","Korpacha washing"],
"Adyol yuvish":["Стирка одеял","Blanket washing"],
"Yostiq yuvish":["Стирка подушек","Pillow washing"],
"Mebel yuvish":["Чистка мебели","Furniture cleaning"],
"Parda yuvish":["Стирка штор","Curtain washing"],
"Fasad yuvish":["Мойка фасадов","Facade washing"],
"Bruschatka yuvish":["Мойка брусчатки","Paving washing"],
"so'm / m²":["сум / м²","UZS / m²"],"dan":["от","from"],"so'm":["сум","UZS"],
"Bonus dasturi":["Бонусная программа","Bonus program"],
"Tez orada: har bir buyurtmadan bonus to'plang.":["Скоро: копите бонусы с каждого заказа.","Coming soon: earn a bonus on every order."],
"Olib ketish":["Забор","Pickup"],"va yetkazib berish":["и доставка","and delivery"],
"Sifat kafolati":["Гарантия качества","Quality guarantee"],"sinchkov tekshiruv":["тщательная проверка","careful inspection"],
"Tajriba":["Опыт","Experience"],"3 yil, 5000+ mijoz":["3 года, 5000+ клиентов","3 years, 5000+ customers"],
"Qo'llab-quvvatlash":["Поддержка","Support"],
"Gilam (1 m²)":["Ковёр (1 м²)","Carpet (1 m²)"],
"Gilam":["Ковёр","Carpet"],"Adyol":["Одеяло","Blanket"],"Ko'rpa":["Курпа","Quilt"],"Ko'rpacha":["Курпача","Korpacha"],"Yostiq":["Подушка","Pillow"],
"Mebel, parda, fasad, bruschatka":["Мебель, шторы, фасад, брусчатка","Furniture, curtains, facade, paving"],
"kelishiladi":["договорная","to be agreed"],
"Chegirma miqdori buyurtma qabul qilinganda aytiladi.":["Размер скидки сообщим при приёме заказа.","We confirm the discount when we take your order."],
"Kerakli narsalarni savatchaga qo'shing. Gilam narxi o'lchovdan keyin aniqlanadi.":["Добавьте нужное в корзину. Цена ковра определяется после замера.","Add what you need. The carpet price is set after measuring."],
"1 m² uchun":["за 1 м²","per 1 m²"],"1 dona":["за 1 шт.","per item"],"xizmat":["услуга","service"],
"Narxi kelishiladi":["Цена договорная","Price on request"],
"Hali hech narsa tanlanmagan":["Пока ничего не выбрано","Nothing selected yet"],
"Xizmatlardan keraklisini tanlang.":["Выберите нужную услугу.","Choose a service."],
"Xizmatlarni ko'rish":["Посмотреть услуги","View services"],
"Olib ketish va keltirish":["Забор и доставка","Pickup and delivery"],"Bepul":["Бесплатно","Free"],
"Taxminiy jami":["Примерный итог","Estimated total"],
"Aniq narx gilam o'lchangandan keyin aytiladi. Aksiya chegirmasi ham shunda hisoblanadi.":["Точную цену назовём после замера. Тогда же учтём скидку.","The exact price is given after measuring, with any discount applied."],
"Ismingiz":["Ваше имя","Your name"],"Ism":["Имя","Name"],"Telefon raqam":["Номер телефона","Phone number"],"Manzil":["Адрес","Address"],
"Mahalla, ko'cha, uy":["Махалля, улица, дом","Neighbourhood, street, house"],"Izoh":["Комментарий","Note"],
"Qulay vaqt va boshqalar":["Удобное время и прочее","Preferred time, etc."],
"SMS orqali buyurtma yuborish":["Отправить заказ по SMS","Send order by SMS"],
"Qo'ng'iroq qilib buyurtma berish":["Заказать по телефону","Order by phone"],
"Buyurtmani yuborish":["Отправить заказ","Send order"],
"Yuborilmoqda...":["Отправляется...","Sending..."],
"Holati":["Статус","Status"],"Kutilmoqda":["Ожидает","Waiting"],"Qabul qilindi":["Принят","Accepted"],"Yuvilmoqda":["Стирается","Washing"],
"Yuvildi":["Выстиран","Washed"],"Tayyor":["Готов","Ready"],"Yetkazildi":["Доставлен","Delivered"],"Bekor qilindi":["Отменён","Cancelled"],
"Buyurtmangiz qabul qilindi. Tez orada qo'ng'iroq qilamiz.":["Ваш заказ принят. Скоро мы позвоним.","Order received. We will call you soon."],
"Oldingi buyurtmangiz hali kutilmoqda. Qo'shimcha bo'lsa, qo'ng'iroq qiling.":["Ваш прошлый заказ ещё ожидает. Чтобы добавить что-то, позвоните.","Your previous order is still waiting. Call us to add anything."],
"Yuborilmadi. Internetni tekshiring yoki SMS yuboring.":["Не отправлено. Проверьте интернет или отправьте SMS.","Not sent. Check your internet or send an SMS."],
"Sizning bonusingiz":["Ваш бонус","Your bonus"],"Bonus":["Бонус","Bonus"],
"Buyurtma berganingizda hisobdan ayriladi.":["Вычитается из суммы заказа.","It is deducted from your order."],
"Bonuslar shu yerda ko'rinadi.":["Здесь будут ваши бонусы.","Your bonuses will appear here."],
"Hozircha aksiya yo'q.":["Пока нет акций.","No deals right now."],
"Narxi keyin hisoblanadi":["Цена будет рассчитана позже","Price is calculated later"],
"Keyin hisoblanadi":["Посчитаем позже","Calculated later"],"Narxi keyin":["Цена позже","Price later"],
"Eni, m":["Ширина, м","Width, m"],"Bo'yi, m":["Длина, м","Length, m"],
"O'lchami yozilmaganlar bu summaga kirmagan.":["Позиции без размеров не входят в эту сумму.","Items without a size are not in this total."],
"O'lchamni yozish shart emas. Aniq narx gilam o'lchangandan keyin aytiladi. Aksiya chegirmasi ham shunda hisoblanadi.":["Размеры указывать не обязательно. Точную цену назовём после замера ковра. Скидка тоже считается тогда.","You don't have to enter sizes. We confirm the exact price after measuring the carpet, including any discount."],
"Nomerni almashtirish uchun «Chiqish»ni bosing.":["Чтобы сменить номер, нажмите «Выйти».","To change the number, tap Sign out."],
"Buyurtmalar":["Заказы","Orders"],"Hali buyurtma yo'q":["Заказов пока нет","No orders yet"],
"Buyurtmalaringiz shu yerda turadi.":["Здесь будут ваши заказы.","Your orders will appear here."],
"SMS'ni qayta ochish":["Открыть SMS снова","Open SMS again"],
"Holatini bilish uchun +998 93 841 89 00 raqamiga qo'ng'iroq qiling.":["Чтобы узнать статус, позвоните +998 93 841 89 00.","To check the status, call +998 93 841 89 00."],
"Profil":["Профиль","Profile"],"Asosiy":["Главная","Home"],
"Qo'ng'iroq qilish":["Позвонить","Call us"],
"Gijduvon tumani, Sarvarida":["Гиждуванский район, Сарварида","Gijduvon district, Sarvarida"],
"Ish vaqti: 08:00–21:00":["Время работы: 08:00–21:00","Open 08:00–21:00"],
"Gijduvon":["Гиждуван","Gijduvon"],"Uchquduq":["Учкудук","Uchquduq"],
"Dasturning yangi versiyasi chiqdi":["Вышла новая версия приложения","A new app version is available"],
"Yangilash uchun tugmani bosing.":["Нажмите кнопку, чтобы обновить.","Tap the button to update."],
"Yangilash":["Обновить","Update"],
"Ismingizni yozing":["Напишите ваше имя","Enter your name"],
"Telefon raqamni to'liq yozing":["Введите номер полностью","Enter the full phone number"],
"Manzilni yozing":["Напишите адрес","Enter your address"],
"SMS oynasida «Yuborish»ni bosing":["В окне SMS нажмите «Отправить»","Press Send in the SMS window"],
"Xush kelibsiz!":["Добро пожаловать!","Welcome!"],
"Kirish uchun telefon raqamingizni yozing.":["Введите номер телефона, чтобы войти.","Enter your phone number to continue."],
"Ismingiz (ixtiyoriy)":["Ваше имя (необязательно)","Your name (optional)"],
"Kirish":["Войти","Sign in"],"Til":["Язык","Language"],"Chiqish":["Выйти","Sign out"],
"Menyu":["Меню","Menu"],"Xabarlar":["Уведомления","Notifications"],"Hudud":["Район","Area"],"Qo'ng'iroq":["Позвонить","Call"],
"Kamaytirish":["Уменьшить","Decrease"],"Ko'paytirish":["Увеличить","Increase"],
"Buxoro":["Бухара","Bukhara"],"Manzilingiz":["Ваш адрес","Your address"],"Manzil":["Адрес","Address"],
"Do'stlarni taklif qiling":["Пригласите друзей","Invite friends"],
"Sizning taklif raqamingiz":["Ваш номер для приглашения","Your invite number"],
"Do'stga yuborish":["Отправить другу","Send to a friend"],
"Matnni nusxalash":["Скопировать текст","Copy the text"],"Nusxalandi":["Скопировано","Copied"],
"Taklif qilingan do'stlar":["Приглашённые друзья","Friends invited"],
"Buyurtmasi yetkazilganlar":["Заказ доставлен","Order delivered"],
"Olingan bonus":["Полученный бонус","Bonus earned"],
"Sizni taklif qilgan do'st raqami (ixtiyoriy)":["Номер друга, который вас пригласил (необязательно)","Number of the friend who invited you (optional)"],
"Ish vaqti":["Время работы","Hours"],
"Raqamni tasdiqlang":["Подтвердите номер", "Verify your number"],
"Telefon raqamingiz egasi ekaningizni tasdiqlash uchun SMS orqali kod yuboramiz.":["Мы отправим код по SMS, чтобы подтвердить, что номер принадлежит вам.", "We will send an SMS code to confirm this number is yours."],
"Kod yuborish":["Отправить код", "Send code"],
"SMS dagi 5 xonali kod":["5-значный код из SMS", "5-digit code from the SMS"],
"Tasdiqlash":["Подтвердить", "Confirm"],
"Kodni qayta yuborish":["Отправить код ещё раз", "Resend code"],
"Bekor qilish":["Отмена", "Cancel"],
"Kod SMS orqali yuborildi":["Код отправлен по SMS", "Code sent by SMS"],
"5 xonali kodni yozing":["Введите 5-значный код", "Enter the 5-digit code"],
"Raqam tasdiqlandi":["Номер подтверждён", "Number verified"],
"Kod noto'g'ri yoki eskirgan":["Код неверный или устарел", "The code is wrong or expired"],
"Ko'p urinish. Birozdan keyin qayta urining":["Слишком много попыток. Повторите позже", "Too many attempts. Try again later"],
"Juda ko'p urinish. Birozdan keyin qayta urining":["Слишком много попыток. Повторите позже", "Too many attempts. Try again later"],
"SMS yuborilmadi. Birozdan keyin qayta urining":["SMS не отправлено. Повторите позже", "SMS was not sent. Try again later"],
"Internetni tekshiring":["Проверьте интернет", "Check your internet"],
"Avval raqamingizni tasdiqlang":["Сначала подтвердите номер", "Please verify your number first"],
"Hozircha buyurtma qabul qilinmayapti":["Сейчас заказы не принимаются", "Orders are paused right now"],
"Hisobni o'chirish":["Удалить аккаунт", "Delete account"],
"Hisobingiz va bonuslaringiz butunlay o'chiriladi. Davom etasizmi?":["Ваш аккаунт и бонусы будут удалены навсегда. Продолжить?", "Your account and bonuses will be deleted permanently. Continue?"],
"Hisobingiz o'chirildi":["Аккаунт удалён", "Your account was deleted"],
"O'chirib bo'lmadi. Internetni tekshiring":["Не удалось удалить. Проверьте интернет", "Could not delete. Check your internet"],
"Maxfiylik siyosati":["Политика конфиденциальности", "Privacy policy"],
"Ma'lumotlaringiz qanday saqlanadi":["Как хранятся ваши данные", "How your data is stored"],
"Biz haqimizda":["О нас", "About us"],
"Olib ketish vaqti":["Время забора", "Pickup time"],
"Bugun":["Сегодня", "Today"],
"Ertaga":["Завтра", "Tomorrow"],
"Indinga":["Послезавтра", "Day after tomorrow"],
"📍 Joylashuvimni yuborish":["📍 Отправить моё местоположение", "📍 Share my location"],
"✓ Joylashuv qo'shildi":["✓ Местоположение добавлено", "✓ Location added"],
"Aniqlanmoqda...":["Определяем...", "Locating..."],
"Joylashuv aniqlanmadi":["Местоположение не определено", "Location not found"],
"Joylashuv aniqlanmadi. Manzilni yozing.":["Местоположение не определено. Напишите адрес.", "Location not found. Please type the address."],
"Xizmatni baholang":["Оцените услугу", "Rate our service"],
"Fikringiz (ixtiyoriy)":["Ваш отзыв (необязательно)", "Your feedback (optional)"],
"Rahmat! Bahoingiz qabul qilindi":["Спасибо! Оценка принята", "Thanks! Your rating was received"],
"Yuborilmadi. Internetni tekshiring":["Не отправлено. Проверьте интернет", "Not sent. Check your internet"]
};
const MAP={sh:'ш',ch:'ч',yo:'ё',yu:'ю',ya:'я',ye:'е',"o'":'ў',"g'":'ғ',a:'а',b:'б',d:'д',f:'ф',g:'г',h:'ҳ',i:'и',j:'ж',k:'к',l:'л',m:'м',n:'н',o:'о',p:'п',q:'қ',r:'р',s:'с',t:'т',u:'у',v:'в',x:'х',y:'й',z:'з',e:'е',c:'с',w:'в',"'":'ъ'};
function cyr(t){
  return t.replace(/SMS'/g,'SMS').replace(/Toza Gilam|oza Gilam|Instagram|SMS|gilam_yuvish_korxonasii| x (?=\d)|m²|sh|ch|yo'|yo|yu|ya|ye|o'|g'|[a-z']/gi,(w,i,all)=>{
    if(/^(Toza Gilam|oza Gilam|Instagram|SMS|gilam_yuvish_korxonasii| x |m²)$/i.test(w))return w;
    const low=w.toLowerCase(), prev=i?all[i-1]:'';
    let out = low==="yo'" ? 'йў' : (low==='e' && !/[a-z'’]/i.test(prev)) ? 'э' : MAP[low];
    if(out===undefined)return w;
    return w[0]!==w[0].toLowerCase()?out[0].toUpperCase()+out.slice(1):out;
  });
}
function tr(s,lang){
  if(lang==='uz')return s;
  const m=s.match(/^(\s*)([\s\S]*?)(\s*)$/), t=m[2];
  if(!t)return s;
  if(lang==='uzc')return m[1]+cyr(t)+m[3];
  const i=lang==='ru'?0:1, one=x=>D[x]?D[x][i]:x;
  let out=D[t]?D[t][i]:null, x;
  if(out===null){
    if((x=t.match(/^(≈ )?([\d ]+) so'm$/)))out=(x[1]||'')+x[2]+' '+one("so'm");
    else if((x=t.match(/^Qayta yuborish \((\d+)\)$/)))out=(i?'Resend (':'Отправить ещё раз (')+x[1]+')';
    else if((x=t.match(/^Har kuni (.+)$/)))out=(i?'Daily ':'Ежедневно ')+x[1];
    else if((x=t.match(/^Buyurtmangiz (.+) kunda tayyor$/)))out=i?`Your order is ready in ${x[1]} days`:`Заказ готов за ${x[1]} дней`;
    else if((x=t.match(/^Holatini bilish uchun (.+) raqamiga qo'ng'iroq qiling\.$/)))out=i?`To check the status, call ${x[1]}.`:`Чтобы узнать статус, позвоните ${x[1]}.`;
    else if((x=t.match(/^Sizga ([\d ]+) so'm bonus berildi!$/)))out=i?`You got a ${x[1]} UZS bonus!`:`Вам начислен бонус ${x[1]} сум!`;
    else if((x=t.match(/^Bonusingiz ([\d ]+) so'm\. ([\d ]+) so'mdan yuqori buyurtmada ishlaydi\.$/)))out=i?`Your bonus: ${x[1]} UZS. It applies to orders over ${x[2]} UZS.`:`Ваш бонус ${x[1]} сум. Действует для заказов от ${x[2]} сум.`;
    else if((x=t.match(/^Do'stingiz ilovani o'rnatib, kirishda sizning raqamingizni yozsa va birinchi buyurtmasi yetkazib berilsa, sizga ([\d ]+) so'm bonus beriladi\.$/)))out=i?`When a friend installs the app, enters your number at sign-in and their first order is delivered, you get a ${x[1]} UZS bonus.`:`Когда друг установит приложение, укажет ваш номер при входе и его первый заказ будет доставлен, вы получите бонус ${x[1]} сум.`;
    else if((x=t.match(/^Chegirma (\d+)%$/)))out=(i?'Discount ':'Скидка ')+x[1]+'%';
    else if((x=t.match(/^−([\d ]+) so'm$/)))out='−'+x[1]+' '+one("so'm");
    else if((x=t.match(/^([\d ]+) so'm \/ m²$/)))out=x[1]+' '+one("so'm / m²");
    else if((x=t.match(/^([\d,]+) m² = ([\d ]+) so'm$/)))out=x[1]+' m² = '+x[2]+' '+one("so'm");
    else if((x=t.match(/^(\d+)-(.+)$/)))out=x[1]+'. '+one(x[2]);
    else if((x=t.match(/^\/ (.+)$/)))out='/ '+one(x[1]);
    else if((x=t.match(/^Ko'rpacha ([\d,]+) m( x \d+)?$/)))out=one("Ko'rpacha")+' '+x[1]+(i?' m':' м')+(x[2]||'');
    else if((x=t.match(/^([\d,]+) m$/)))out=x[1]+(i?' m':' м');
    else if((x=t.match(/^(.+?)( x \d+(?: m²)?)$/)))out=one(x[1])+x[2];
    else if((x=t.match(/^(.+) qo'shildi$/)))out=tr(x[1],lang)+(i?' added':' — добавлено');
    else if((x=t.match(/^(.+) qo'shish$/)))out=(i?'Add ':'Добавить: ')+one(x[1]);
    else out=t;
  }
  return m[1]+out+m[3];
}
let lang='uz';
try{lang=JSON.parse(localStorage.getItem('lang'))||'uz'}catch(e){}
const seen=new WeakMap(), ATTR=['placeholder','aria-label'];
function textNode(n){
  if(n.parentElement&&n.parentElement.closest('[data-notr],script,style'))return;
  let r=seen.get(n);
  if(!r||r.shown!==n.nodeValue)r={src:n.nodeValue};
  r.shown=tr(r.src,lang); seen.set(n,r);
  if(n.nodeValue!==r.shown)n.nodeValue=r.shown;
}
function element(e){
  if(e.closest('[data-notr]'))return;
  for(const a of ATTR){ if(!e.hasAttribute(a))continue;
    const k='data-src-'+a, shown='data-shown-'+a, v=e.getAttribute(a);
    const src=e.getAttribute(shown)===v?e.getAttribute(k):v, out=tr(src,lang);
    e.setAttribute(k,src); e.setAttribute(shown,out); if(v!==out)e.setAttribute(a,out); }
}
function walk(root){
  if(root.nodeType===3)return textNode(root);
  if(root.nodeType!==1)return;
  element(root);
  const w=document.createTreeWalker(root,NodeFilter.SHOW_TEXT|NodeFilter.SHOW_ELEMENT);
  let n; while((n=w.nextNode())) n.nodeType===3?textNode(n):element(n);
}
new MutationObserver(list=>list.forEach(m=>{
  if(m.type==='characterData')textNode(m.target); else m.addedNodes.forEach(walk)}))
  .observe(document.body,{subtree:true,childList:true,characterData:true});
window.setLang=l=>{lang=l;try{localStorage.setItem('lang',JSON.stringify(l))}catch(e){}
  document.documentElement.lang={uz:'uz',uzc:'uz-Cyrl',ru:'ru',en:'en'}[l];
  walk(document.body);
  document.querySelectorAll('[data-lang]').forEach(b=>b.classList.toggle('on',b.dataset.lang===l))};
window.setLang(lang);
})();
