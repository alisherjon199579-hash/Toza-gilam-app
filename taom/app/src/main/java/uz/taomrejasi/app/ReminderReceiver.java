package uz.taomrejasi.app;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.text.TextUtils;
import org.json.JSONArray;
import org.json.JSONObject;
import java.util.ArrayList;
import java.util.Calendar;
import java.util.List;

public class ReminderReceiver extends BroadcastReceiver {

    @Override
    public void onReceive(Context ctx, Intent intent){
        String mealTime = intent.getStringExtra("mealTime");
        int notifId = intent.getIntExtra("notifId", 6000);
        if(mealTime == null) mealTime = "";

        String todayName = todayDayName();

        List<String> meals = new ArrayList<>();
        String planJson = DataStore.getPlan(ctx);
        if(planJson != null){
            try{
                JSONObject planObj = new JSONObject(planJson);
                JSONArray dayArr = planObj.optJSONArray(todayName);
                if(dayArr != null){
                    for(int i = 0; i < dayArr.length(); i++){
                        JSONObject m = dayArr.optJSONObject(i);
                        if(m != null && mealTime.equals(m.optString("time"))){
                            meals.add(m.optString("name"));
                        }
                    }
                }
            }catch(Exception ignored){}
        }

        List<String> shoppingList = new ArrayList<>();
        String shoppingJson = DataStore.getShopping(ctx);
        if(shoppingJson != null){
            try{
                JSONArray arr = new JSONArray(shoppingJson);
                for(int i = 0; i < arr.length(); i++){
                    String s = arr.optString(i, null);
                    if(s != null) shoppingList.add(s);
                }
            }catch(Exception ignored){}
        }

        StringBuilder text = new StringBuilder();
        if(meals.isEmpty()){
            text.append("Bu vaqtga taom belgilanmagan.");
        } else {
            text.append(TextUtils.join(", ", meals));
        }
        if(!shoppingList.isEmpty()){
            text.append("\n\nBozordan kerak:\n").append(TextUtils.join("\n", shoppingList));
        }

        NotificationHelper.show(ctx, notifId, "Taom rejasi — " + mealTime, text.toString());
    }

    private static String todayDayName(){
        int dow = Calendar.getInstance().get(Calendar.DAY_OF_WEEK);
        switch(dow){
            case Calendar.MONDAY: return "Dushanba";
            case Calendar.TUESDAY: return "Seshanba";
            case Calendar.WEDNESDAY: return "Chorshanba";
            case Calendar.THURSDAY: return "Payshanba";
            case Calendar.FRIDAY: return "Juma";
            case Calendar.SATURDAY: return "Shanba";
            default: return "Yakshanba";
        }
    }
}
