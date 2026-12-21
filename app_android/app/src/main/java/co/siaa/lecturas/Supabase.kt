package co.siaa.lecturas

import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder

class ErrorRed(msg: String, val codigo: Int = 0) : Exception(msg)

/** Cliente mínimo de Supabase (Auth, REST y Storage) con HttpURLConnection, sin librerías externas. */
class Supabase(private val db: Db) {
    val url get() = (db.ajuste("url") ?: BuildConfig.SUPABASE_URL).trimEnd('/')
    private val key get() = db.ajuste("key") ?: BuildConfig.SUPABASE_KEY
    val bucket get() = db.ajuste("bucket") ?: BuildConfig.BUCKET
    val email get() = db.ajuste("email")
    val conectado get() = db.ajuste("refresh") != null

    private fun pedir(metodo: String, ruta: String, cuerpo: ByteArray? = null, tipo: String = "application/json",
                      extra: Map<String, String> = emptyMap(), conToken: Boolean = true): String {
        val c = URL(url + ruta).openConnection() as HttpURLConnection
        c.requestMethod = metodo
        c.connectTimeout = 10000
        c.readTimeout = 30000
        c.setRequestProperty("apikey", key)
        if (conToken) c.setRequestProperty("Authorization", "Bearer ${token()}")
        extra.forEach { (k, v) -> c.setRequestProperty(k, v) }
        if (cuerpo != null) {
            c.doOutput = true
            c.setRequestProperty("Content-Type", tipo)
            c.outputStream.use { it.write(cuerpo) }
        }
        val codigo = c.responseCode
        val texto = (if (codigo < 400) c.inputStream else c.errorStream)?.bufferedReader()?.use { it.readText() } ?: ""
        c.disconnect()
        if (codigo >= 400) throw ErrorRed(mensaje(texto, codigo), codigo)
        return texto
    }

    private fun mensaje(texto: String, codigo: Int): String = try {
        val j = JSONObject(texto)
        j.optString("error_description").ifBlank { j.optString("msg") }.ifBlank { j.optString("message") }
            .ifBlank { "Error $codigo" }
    } catch (e: Exception) { "Error $codigo" }

    // ---------------------------------------------------------------------------------------- sesión
    fun ingresar(email: String, clave: String) {
        val r = JSONObject(pedir("POST", "/auth/v1/token?grant_type=password",
            JSONObject().put("email", email).put("password", clave).toString().toByteArray(), conToken = false))
        guardarSesion(r)
        db.ponerAjuste("email", email)
    }

    fun salir() { listOf("access", "refresh", "expira").forEach { db.ponerAjuste(it, null) } }

    private fun guardarSesion(r: JSONObject) {
        db.ponerAjuste("access", r.getString("access_token"))
        db.ponerAjuste("refresh", r.getString("refresh_token"))
        db.ponerAjuste("expira", (System.currentTimeMillis() / 1000 + r.optLong("expires_in", 3600) - 60).toString())
    }

    private fun token(): String {
        val expira = db.ajuste("expira")?.toLongOrNull() ?: 0
        if (System.currentTimeMillis() / 1000 >= expira) {
            val refresh = db.ajuste("refresh") ?: throw ErrorRed("Inicie sesión", 401)
            val r = JSONObject(pedir("POST", "/auth/v1/token?grant_type=refresh_token",
                JSONObject().put("refresh_token", refresh).toString().toByteArray(), conToken = false))
            guardarSesion(r)
        }
        return db.ajuste("access") ?: throw ErrorRed("Inicie sesión", 401)
    }

    // ---------------------------------------------------------------------------------------- datos
    fun descargarPadron(): List<Predio> {
        val ult = JSONArray(pedir("GET", "/rest/v1/movil_padron?select=periodo&order=periodo.desc&limit=1"))
        if (ult.length() == 0) return emptyList()
        val periodo = ult.getJSONObject(0).getString("periodo")
        val filas = mutableListOf<Predio>()
        var desde = 0
        while (true) {
            val p = URLEncoder.encode(periodo, "UTF-8")
            val arr = JSONArray(pedir("GET", "/rest/v1/movil_padron?periodo=eq.$p&select=*&order=ruta,orden&offset=$desde&limit=1000"))
            for (i in 0 until arr.length()) {
                val o = arr.getJSONObject(i)
                filas += Predio(o.getString("periodo"), o.getString("codigo"), o.getString("nombre"),
                    o.getString("direccion"), o.optString("barrio", ""), o.optString("ruta", ""), o.optInt("orden"),
                    if (o.isNull("medidor")) null else o.getString("medidor"),
                    if (o.isNull("lectura_anterior")) null else o.getInt("lectura_anterior"), o.optInt("promedio"),
                    if (o.isNull("latitud")) null else o.getDouble("latitud"),
                    if (o.isNull("longitud")) null else o.getDouble("longitud"))
            }
            if (arr.length() < 1000) break
            desde += 1000
        }
        return filas
    }

    fun subirFoto(archivo: File, ruta: String) {
        pedir("POST", "/storage/v1/object/$bucket/$ruta", archivo.readBytes(), "image/jpeg", mapOf("x-upsert" to "true"))
    }

    fun enviarLectura(l: LecturaLocal) {
        val j = JSONObject().put("id_local", l.idLocal).put("periodo", l.periodo).put("codigo", l.codigo)
            .put("lectura_actual", l.lecturaActual ?: JSONObject.NULL).put("novedad", l.novedad)
            .put("observacion", l.observacion).put("latitud", l.latitud ?: JSONObject.NULL)
            .put("longitud", l.longitud ?: JSONObject.NULL).put("foto", l.fotoRemota ?: JSONObject.NULL)
            .put("tomada_en", l.tomadaEn)
        pedir("POST", "/rest/v1/movil_lectura?on_conflict=id_local", j.toString().toByteArray(),
            extra = mapOf("Prefer" to "resolution=ignore-duplicates,return=minimal"))
    }
}
