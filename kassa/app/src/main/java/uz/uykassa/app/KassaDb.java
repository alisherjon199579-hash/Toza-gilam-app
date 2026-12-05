package uz.uykassa.app;

import android.content.ContentValues;
import android.content.Context;
import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import android.database.sqlite.SQLiteOpenHelper;

import java.util.ArrayList;
import java.util.List;

/** Uy kassasi uchun mahalliy SQLite baza: har bir kirim/chiqim yozuvini saqlaydi. */
public class KassaDb extends SQLiteOpenHelper {

    public static final String[] TOIFALAR = {
            "Oziq-ovqat", "Kommunal", "Transport", "Kiyim-kechak", "Ta'lim",
            "Sog'liqni saqlash", "Ko'ngilochar", "Maosh/Daromad", "Boshqa"
    };

    public static class Entry {
        public long id;
        public String date;     // yyyy-MM-dd
        public String desc;
        public String category;
        public double income;
        public double expense;
    }

    private static final String DB_NAME = "kassa.db";
    private static final int DB_VERSION = 1;

    public KassaDb(Context ctx) {
        super(ctx, DB_NAME, null, DB_VERSION);
    }

    @Override
    public void onCreate(SQLiteDatabase db) {
        db.execSQL("CREATE TABLE entries (" +
                "id INTEGER PRIMARY KEY AUTOINCREMENT," +
                "date TEXT NOT NULL," +
                "desc TEXT," +
                "category TEXT," +
                "income REAL NOT NULL DEFAULT 0," +
                "expense REAL NOT NULL DEFAULT 0)");
    }

    @Override
    public void onUpgrade(SQLiteDatabase db, int oldV, int newV) {
        // Hozircha versiya 1 dan boshlanadi, keyingi yangilanishlarda shu yerga ALTER TABLE qo'shiladi.
    }

    public long insert(String date, String desc, String category, double income, double expense) {
        SQLiteDatabase db = getWritableDatabase();
        ContentValues cv = new ContentValues();
        cv.put("date", date);
        cv.put("desc", desc);
        cv.put("category", category);
        cv.put("income", income);
        cv.put("expense", expense);
        return db.insert("entries", null, cv);
    }

    public void delete(long id) {
        getWritableDatabase().delete("entries", "id=?", new String[]{String.valueOf(id)});
    }

    /** Barcha yozuvlar, eng yangisi birinchi. */
    public List<Entry> all() {
        List<Entry> out = new ArrayList<Entry>();
        Cursor c = getReadableDatabase().rawQuery(
                "SELECT id,date,desc,category,income,expense FROM entries ORDER BY date DESC, id DESC", null);
        try {
            while (c.moveToNext()) out.add(fromCursor(c));
        } finally {
            c.close();
        }
        return out;
    }

    /** Berilgan oy oralig'idagi yozuvlar (yyyy-MM-dd formatda, ikkalasi ham kiritiladi). */
    public List<Entry> inRange(String fromDate, String toDate) {
        List<Entry> out = new ArrayList<Entry>();
        Cursor c = getReadableDatabase().rawQuery(
                "SELECT id,date,desc,category,income,expense FROM entries WHERE date>=? AND date<=? ORDER BY date ASC, id ASC",
                new String[]{fromDate, toDate});
        try {
            while (c.moveToNext()) out.add(fromCursor(c));
        } finally {
            c.close();
        }
        return out;
    }

    private Entry fromCursor(Cursor c) {
        Entry e = new Entry();
        e.id = c.getLong(0);
        e.date = c.getString(1);
        e.desc = c.getString(2);
        e.category = c.getString(3);
        e.income = c.getDouble(4);
        e.expense = c.getDouble(5);
        return e;
    }

    /** Barcha davr bo'yicha umumiy qoldiq (boshlang'ich qoldiq + barcha kirim - barcha chiqim). */
    public double totalBalance(double initial) {
        Cursor c = getReadableDatabase().rawQuery(
                "SELECT COALESCE(SUM(income),0), COALESCE(SUM(expense),0) FROM entries", null);
        try {
            if (c.moveToFirst()) {
                return initial + c.getDouble(0) - c.getDouble(1);
            }
        } finally {
            c.close();
        }
        return initial;
    }
}
