package co.aquamana.recolectores;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;

import org.json.JSONObject;

/** Llamadas a la API de SIAA (recolección). Siempre por HTTPS. */
final class Api {
    static final class Respuesta {
        final int codigo;
        final JSONObject cuerpo;
        Respuesta(int codigo, JSONObject cuerpo) { this.codigo = codigo; this.cuerpo = cuerpo; }
        String error() { return cuerpo != null ? cuerpo.optString("error", "Error " + codigo) : "Sin conexión"; }
    }

    static Respuesta llamar(String metodo, String ruta, String token, JSONObject datos) {
        HttpURLConnection c = null;
        try {
            c = (HttpURLConnection) new URL(BuildConfig.BASE_URL + ruta).openConnection();
            c.setRequestMethod(metodo);
            c.setConnectTimeout(15000);
            c.setReadTimeout(30000);
            c.setRequestProperty("Accept", "application/json");
            if (token != null && !token.isEmpty()) c.setRequestProperty("Authorization", "Bearer " + token);
            if (datos != null) {
                c.setDoOutput(true);
                c.setRequestProperty("Content-Type", "application/json; charset=utf-8");
                try (OutputStream o = c.getOutputStream()) { o.write(datos.toString().getBytes(StandardCharsets.UTF_8)); }
            }
            int codigo = c.getResponseCode();
            InputStream in = codigo < 400 ? c.getInputStream() : c.getErrorStream();
            JSONObject cuerpo = null;
            if (in != null) {
                ByteArrayOutputStream b = new ByteArrayOutputStream();
                byte[] buf = new byte[4096];
                int n;
                while ((n = in.read(buf)) > 0) b.write(buf, 0, n);
                in.close();
                try { cuerpo = new JSONObject(b.toString("UTF-8")); } catch (Exception ignored) { }
            }
            return new Respuesta(codigo, cuerpo);
        } catch (Exception e) {
            return new Respuesta(0, null);  // sin señal: se reintenta después
        } finally {
            if (c != null) c.disconnect();
        }
    }

    private Api() {}
}
