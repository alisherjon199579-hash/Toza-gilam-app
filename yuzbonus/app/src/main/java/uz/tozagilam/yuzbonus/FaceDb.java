package uz.tozagilam.yuzbonus;

import android.content.ContentValues;
import android.content.Context;
import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import android.database.sqlite.SQLiteOpenHelper;

import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.util.ArrayList;
import java.util.List;

/**
 * Mijozlar va ularning yuz "embedding" (128 o'lchamli vektor) ma'lumotlarini
 * saqlovchi mahalliy SQLite baza.
 */
public class FaceDb extends SQLiteOpenHelper {

    private static final String DB_NAME = "yuzbonus.db";
    private static final int DB_VERSION = 1;

    public FaceDb(Context context) {
        super(context, DB_NAME, null, DB_VERSION);
    }

    @Override
    public void onCreate(SQLiteDatabase db) {
        db.execSQL("CREATE TABLE customers (" +
                "id INTEGER PRIMARY KEY AUTOINCREMENT," +
                "name TEXT NOT NULL," +
                "phone TEXT," +
                "embedding BLOB NOT NULL," +
                "bonus_balance INTEGER NOT NULL DEFAULT 0," +
                "created_at INTEGER NOT NULL," +
                "last_bonus_at INTEGER NOT NULL DEFAULT 0)");
        db.execSQL("CREATE TABLE visits (" +
                "id INTEGER PRIMARY KEY AUTOINCREMENT," +
                "customer_id INTEGER," +
                "seen_at INTEGER NOT NULL," +
                "bonus_given INTEGER NOT NULL DEFAULT 0)");
    }

    @Override
    public void onUpgrade(SQLiteDatabase db, int oldVersion, int newVersion) {
        db.execSQL("DROP TABLE IF EXISTS visits");
        db.execSQL("DROP TABLE IF EXISTS customers");
        onCreate(db);
    }

    public static byte[] floatsToBytes(float[] values) {
        ByteBuffer buf = ByteBuffer.allocate(values.length * 4).order(ByteOrder.LITTLE_ENDIAN);
        for (float v : values) buf.putFloat(v);
        return buf.array();
    }

    public static float[] bytesToFloats(byte[] bytes) {
        ByteBuffer buf = ByteBuffer.wrap(bytes).order(ByteOrder.LITTLE_ENDIAN);
        float[] values = new float[bytes.length / 4];
        for (int i = 0; i < values.length; i++) values[i] = buf.getFloat();
        return values;
    }

    public long addCustomer(String name, String phone, float[] embedding) {
        SQLiteDatabase db = getWritableDatabase();
        ContentValues cv = new ContentValues();
        cv.put("name", name);
        cv.put("phone", phone);
        cv.put("embedding", floatsToBytes(embedding));
        cv.put("created_at", System.currentTimeMillis());
        cv.put("last_bonus_at", 0);
        return db.insert("customers", null, cv);
    }

    public List<Customer> allCustomers() {
        List<Customer> result = new ArrayList<>();
        SQLiteDatabase db = getReadableDatabase();
        try (Cursor c = db.rawQuery(
                "SELECT id, name, phone, embedding, bonus_balance, last_bonus_at FROM customers", null)) {
            while (c.moveToNext()) {
                long id = c.getLong(0);
                String name = c.getString(1);
                String phone = c.getString(2);
                float[] embedding = bytesToFloats(c.getBlob(3));
                int bonusBalance = c.getInt(4);
                long lastBonusAt = c.getLong(5);
                result.add(new Customer(id, name, phone, embedding, bonusBalance, lastBonusAt));
            }
        }
        return result;
    }

    public void recordVisit(long customerId, boolean bonusGiven) {
        SQLiteDatabase db = getWritableDatabase();
        ContentValues cv = new ContentValues();
        cv.put("customer_id", customerId);
        cv.put("seen_at", System.currentTimeMillis());
        cv.put("bonus_given", bonusGiven ? 1 : 0);
        db.insert("visits", null, cv);

        if (bonusGiven) {
            db.execSQL(
                    "UPDATE customers SET bonus_balance = bonus_balance + 1, last_bonus_at = ? WHERE id = ?",
                    new Object[]{System.currentTimeMillis(), customerId});
        }
    }
}
