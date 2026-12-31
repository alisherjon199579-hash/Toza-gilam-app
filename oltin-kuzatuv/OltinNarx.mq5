//+------------------------------------------------------------------+
//| Oltin Kuzatuv: grafikdagi jonli Bid narxni serverga yuboradi.    |
//| Savdo ochmaydi, yopmaydi va hisob ma'lumotini yubormaydi.        |
//+------------------------------------------------------------------+
#property strict
input string Manzil = "https://oltin.162-250-122-181.sslip.io/api/tick";
input string Kalit  = "";   // serverdagi mt5-token fayli ichidagi kalit

double oxirgi = 0;
ulong  yuborildi = 0;

int OnInit()
{
   if(StringLen(Kalit) < 20) { Alert("Kalit kiritilmagan"); return INIT_PARAMETERS_INCORRECT; }
   EventSetMillisecondTimer(100);
   return INIT_SUCCEEDED;
}

void OnDeinit(const int reason) { EventKillTimer(); Comment(""); }

void OnTimer()
{
   MqlTick t;
   if(!SymbolInfoTick(_Symbol, t) || t.bid <= 0) return;
   if(TimeTradeServer() - t.time > 60) return;                              // bozor yopiq yoki aloqa yo'q
   if(t.bid == oxirgi && GetTickCount64() - yuborildi < 2000) return;       // o'zgarmasa 2 soniyada bir marta

   string body = "{\"bid\":" + DoubleToString(t.bid, _Digits) + "}";
   char data[], javob[];
   string sarlavha;
   int n = StringToCharArray(body, data, 0, WHOLE_ARRAY, CP_UTF8) - 1;
   ArrayResize(data, n);
   ResetLastError();
   int kod = WebRequest("POST", Manzil, "Content-Type: application/json\r\nX-Token: " + Kalit + "\r\n",
                        3000, data, javob, sarlavha);
   yuborildi = GetTickCount64();
   if(kod == 204) { oxirgi = t.bid; Comment("Oltin Kuzatuv: ulangan, ", DoubleToString(t.bid, _Digits)); }
   else if(kod == -1) Comment("Oltin Kuzatuv: ulanmadi (xato ", GetLastError(), "). WebRequest ruxsatini tekshiring.");
   else Comment("Oltin Kuzatuv: server rad etdi, kod ", kod);
}
