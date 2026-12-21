package co.siaa.lecturas

import java.io.File

/** Sube las lecturas guardadas en el celular. Se llama al guardar, al abrir la app y al volver la señal. */
class Sincronizador(private val db: Db, private val api: Supabase, private val dirFotos: File) {
    @Volatile var trabajando = false

    fun enviarPendientes(): Pair<Int, String?> {
        if (trabajando || !api.conectado) return 0 to null
        trabajando = true
        var enviadas = 0
        var error: String? = null
        try {
            for (l in db.pendientes()) {
                try {
                    var actual = l
                    if (l.fotoLocal != null && l.fotoRemota == null) {
                        val f = File(dirFotos, l.fotoLocal)
                        if (f.exists()) {
                            val ruta = "movil/${l.periodo}/${l.codigo}_${l.idLocal.take(8)}.jpg"
                            api.subirFoto(f, ruta)
                            actual = actual.copy(fotoRemota = ruta)
                            db.guardar(actual)
                        }
                    }
                    api.enviarLectura(actual)
                    db.guardar(actual.copy(enviada = true, error = null))
                    enviadas++
                } catch (e: ErrorRed) {
                    if (e.codigo in 400..499 && e.codigo != 401 && e.codigo != 408 && e.codigo != 429) {
                        db.guardar(l.copy(error = e.message))  // dato rechazado: se muestra al lector
                    } else throw e
                }
            }
        } catch (e: Exception) {
            error = e.message ?: "Sin conexión"
        } finally {
            trabajando = false
        }
        return enviadas to error
    }
}
