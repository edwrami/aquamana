package co.aquamana.recolectores;

import android.content.Context;
import android.content.SharedPreferences;

/** Datos guardados en el celular: modo escogido y sesión del conductor o empleado. */
final class Prefs {
    static SharedPreferences de(Context c) {
        return c.getSharedPreferences("recolectores", Context.MODE_PRIVATE);
    }

    /** Identificador de este teléfono (un solo usuario por teléfono). */
    static String equipo(Context c) {
        String e = de(c).getString("equipo", "");
        if (e.isEmpty()) {
            e = java.util.UUID.randomUUID().toString();
            de(c).edit().putString("equipo", e).apply();
        }
        return e;
    }

    static String tipo(Context c) { return de(c).getString("tipo", ""); }
    static boolean esPersonal(Context c) {
        String t = tipo(c);
        return "CONDUCTOR".equals(t) || "EMPLEADO".equals(t);
    }

    static String token(Context c) { return de(c).getString("token", ""); }
    static boolean transmitiendo(Context c) { return de(c).getBoolean("transmitiendo", false); }
    static void transmitiendo(Context c, boolean v) { de(c).edit().putBoolean("transmitiendo", v).apply(); }
    static int intervalo(Context c) { return de(c).getInt("intervalo", 10); }

    static void sesion(Context c, String token, org.json.JSONObject j) {
        org.json.JSONObject veh = j.optJSONObject("vehiculo");
        de(c).edit().putString("token", token).putString("tipo", j.optString("tipo"))
                .putString("nombre", j.optString("nombre")).putString("placa", veh != null ? veh.optString("placa") : "")
                .putInt("intervalo", j.optInt("intervalo", 10)).putBoolean("transmite", j.optBoolean("transmite"))
                .putString("motivo", j.optString("motivo")).apply();
    }

    static void cerrarSesion(Context c) {
        de(c).edit().remove("token").remove("tipo").remove("nombre").remove("placa").remove("transmite")
                .remove("motivo").putBoolean("transmitiendo", false).apply();
    }

    private Prefs() {}
}
