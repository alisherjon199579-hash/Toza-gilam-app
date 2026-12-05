package uz.taomrejasi.app;

import android.content.Context;
import android.content.SharedPreferences;

/** Reja va ombor ma'lumotlarini WebView tashqarisida ham o'qish uchun saqlaydi. */
public class DataStore {
    private static final String PREFS = "taomrejasi_native";
    private static final String KEY_PLAN = "plan_json";
    private static final String KEY_OMBOR = "ombor_json";
    private static final String KEY_SHOPPING = "shopping_json";

    public static void savePlan(Context ctx, String json){
        prefs(ctx).edit().putString(KEY_PLAN, json).apply();
    }

    public static void saveOmbor(Context ctx, String json){
        prefs(ctx).edit().putString(KEY_OMBOR, json).apply();
    }

    public static void saveShopping(Context ctx, String json){
        prefs(ctx).edit().putString(KEY_SHOPPING, json).apply();
    }

    public static String getPlan(Context ctx){
        return prefs(ctx).getString(KEY_PLAN, null);
    }

    public static String getOmbor(Context ctx){
        return prefs(ctx).getString(KEY_OMBOR, null);
    }

    public static String getShopping(Context ctx){
        return prefs(ctx).getString(KEY_SHOPPING, null);
    }

    private static SharedPreferences prefs(Context ctx){
        return ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
    }
}
