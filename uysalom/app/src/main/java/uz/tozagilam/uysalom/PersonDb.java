package uz.tozagilam.uysalom;

import android.content.ContentValues;
import android.content.Context;
import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import android.database.sqlite.SQLiteOpenHelper;

import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.util.ArrayList;
import java.util.List;

public class PersonDb extends SQLiteOpenHelper {

    private static final String DB_NAME = "uysalom.db";
    private static final int DB_VERSION = 1;

    public PersonDb(Context context) {
        super(context, DB_NAME, null, DB_VERSION);
    }

    @Override
    public void onCreate(SQLiteDatabase db) {
        db.execSQL("CREATE TABLE people (" +
                "id INTEGER PRIMARY KEY AUTOINCREMENT," +
                "name TEXT NOT NULL," +
                "embedding BLOB NOT NULL," +
                "audio_path TEXT," +
                "created_at INTEGER NOT NULL," +
                "last_greeted_at INTEGER NOT NULL DEFAULT 0)");
    }

    @Override
    public void onUpgrade(SQLiteDatabase db, int oldVersion, int newVersion) {
        db.execSQL("DROP TABLE IF EXISTS people");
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

    public long addPerson(String name, float[] embedding, String audioPath) {
        SQLiteDatabase db = getWritableDatabase();
        ContentValues cv = new ContentValues();
        cv.put("name", name);
        cv.put("embedding", floatsToBytes(embedding));
        cv.put("audio_path", audioPath);
        cv.put("created_at", System.currentTimeMillis());
        cv.put("last_greeted_at", 0);
        return db.insert("people", null, cv);
    }

    public List<Person> allPeople() {
        List<Person> result = new ArrayList<>();
        SQLiteDatabase db = getReadableDatabase();
        try (Cursor c = db.rawQuery(
                "SELECT id, name, embedding, audio_path, last_greeted_at FROM people", null)) {
            while (c.moveToNext()) {
                long id = c.getLong(0);
                String name = c.getString(1);
                float[] embedding = bytesToFloats(c.getBlob(2));
                String audioPath = c.getString(3);
                long lastGreetedAt = c.getLong(4);
                result.add(new Person(id, name, embedding, audioPath, lastGreetedAt));
            }
        }
        return result;
    }

    public void markGreeted(long personId) {
        SQLiteDatabase db = getWritableDatabase();
        db.execSQL("UPDATE people SET last_greeted_at = ? WHERE id = ?",
                new Object[]{System.currentTimeMillis(), personId});
    }
}
