package co.aquamana.recolectores;

import android.content.Context;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;

import org.json.JSONArray;
import org.json.JSONObject;

/** Puntos pendientes de enviar (sin señal se acumulan aquí y se suben cuando vuelve la conexión). */
final class Cola {
    private static final int MAXIMO = 30000;
    private static final Object CANDADO = new Object();

    private static File archivo(Context c) { return new File(c.getFilesDir(), "pendientes.jsonl"); }

    static void agregar(Context c, double lat, double lng, long t) {
        synchronized (CANDADO) {
            try (FileOutputStream o = new FileOutputStream(archivo(c), true)) {
                o.write((lat + "," + lng + "," + t + "\n").getBytes(StandardCharsets.UTF_8));
            } catch (Exception ignored) { }
        }
    }

    static List<String> leer(Context c) {
        synchronized (CANDADO) {
            try {
                File f = archivo(c);
                if (!f.exists()) return new ArrayList<>();
                List<String> l = new ArrayList<>();
                try (BufferedReader r = new BufferedReader(new InputStreamReader(new FileInputStream(f),
                        StandardCharsets.UTF_8))) {
                    String linea;
                    while ((linea = r.readLine()) != null) if (!linea.isEmpty()) l.add(linea);
                }
                return l.size() > MAXIMO ? new ArrayList<>(l.subList(l.size() - MAXIMO, l.size())) : l;
            } catch (Exception e) {
                return new ArrayList<>();
            }
        }
    }

    /** Quita los primeros n puntos (los que el servidor ya recibió). */
    static void quitar(Context c, int n) {
        synchronized (CANDADO) {
            List<String> l = leer(c);
            List<String> resto = n >= l.size() ? new ArrayList<>() : l.subList(n, l.size());
            try (FileOutputStream o = new FileOutputStream(archivo(c), false)) {
                for (String s : resto) o.write((s + "\n").getBytes(StandardCharsets.UTF_8));
            } catch (Exception ignored) { }
        }
    }

    static int cantidad(Context c) { return leer(c).size(); }

    static JSONArray lote(List<String> lineas, int max) throws Exception {
        JSONArray a = new JSONArray();
        for (int i = 0; i < Math.min(max, lineas.size()); i++) {
            String[] p = lineas.get(i).split(",");
            if (p.length < 3) continue;
            a.put(new JSONObject().put("lat", Double.parseDouble(p[0])).put("lng", Double.parseDouble(p[1]))
                    .put("t", Long.parseLong(p[2])));
        }
        return a;
    }

    static void vaciar(Context c) { synchronized (CANDADO) { archivo(c).delete(); } }

    private Cola() {}
}
