package co.siaa.lecturas

import android.content.ContentValues
import android.content.Context
import android.database.Cursor
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper

data class Predio(
    val periodo: String, val codigo: String, val nombre: String, val direccion: String, val barrio: String,
    val ruta: String, val orden: Int, val medidor: String?, val lecturaAnterior: Int?, val promedio: Int,
    val latitud: Double?, val longitud: Double?, val leida: Boolean = false,
)

data class LecturaLocal(
    val idLocal: String, val periodo: String, val codigo: String, val lecturaActual: Int?, val novedad: String,
    val observacion: String, val latitud: Double?, val longitud: Double?, val fotoLocal: String?,
    val fotoRemota: String?, val tomadaEn: String, val enviada: Boolean, val error: String?,
)

/** Base de datos del celular: el padrón descargado y las lecturas que aún no se han enviado. */
class Db(ctx: Context) : SQLiteOpenHelper(ctx, "siaa_lecturas.db", null, 1) {
    override fun onCreate(db: SQLiteDatabase) {
        db.execSQL("""create table padron (periodo text, codigo text primary key, nombre text, direccion text,
            barrio text, ruta text, orden integer, medidor text, lectura_anterior integer, promedio integer,
            latitud real, longitud real)""")
        db.execSQL("""create table lectura (id_local text primary key, periodo text, codigo text,
            lectura_actual integer, novedad text, observacion text, latitud real, longitud real, foto_local text,
            foto_remota text, tomada_en text, enviada integer default 0, error text)""")
        db.execSQL("create index lectura_codigo on lectura (periodo, codigo)")
        db.execSQL("create table ajustes (clave text primary key, valor text)")
    }

    override fun onUpgrade(db: SQLiteDatabase, oldVersion: Int, newVersion: Int) {}

    fun ajuste(clave: String): String? = readableDatabase.rawQuery("select valor from ajustes where clave=?",
        arrayOf(clave)).use { if (it.moveToFirst()) it.getString(0) else null }

    fun ponerAjuste(clave: String, valor: String?) {
        writableDatabase.insertWithOnConflict("ajustes", null, ContentValues().apply {
            put("clave", clave); put("valor", valor)
        }, SQLiteDatabase.CONFLICT_REPLACE)
    }

    fun reemplazarPadron(filas: List<Predio>) {
        val db = writableDatabase
        db.beginTransaction()
        try {
            db.delete("padron", null, null)
            for (p in filas) {
                db.insert("padron", null, ContentValues().apply {
                    put("periodo", p.periodo); put("codigo", p.codigo); put("nombre", p.nombre)
                    put("direccion", p.direccion); put("barrio", p.barrio); put("ruta", p.ruta); put("orden", p.orden)
                    put("medidor", p.medidor); put("lectura_anterior", p.lecturaAnterior); put("promedio", p.promedio)
                    put("latitud", p.latitud); put("longitud", p.longitud)
                })
            }
            db.setTransactionSuccessful()
        } finally { db.endTransaction() }
    }

    fun buscar(texto: String, ruta: String?, soloPendientes: Boolean): List<Predio> {
        val cond = mutableListOf<String>()
        val args = mutableListOf<String>()
        if (texto.isNotBlank()) {
            cond += "(p.codigo like ? or p.nombre like ? or p.direccion like ? or p.medidor like ?)"
            repeat(4) { args += "%${texto.trim()}%" }
        }
        if (!ruta.isNullOrBlank()) { cond += "p.ruta = ?"; args += ruta }
        if (soloPendientes) cond += "l.id_local is null"
        val where = if (cond.isEmpty()) "" else "where " + cond.joinToString(" and ")
        val sql = """select p.*, (l.id_local is not null) as leida from padron p
            left join lectura l on l.periodo = p.periodo and l.codigo = p.codigo $where
            group by p.codigo order by p.ruta, p.orden, p.codigo limit 300"""
        return readableDatabase.rawQuery(sql, args.toTypedArray()).use { c -> generateSequence { if (c.moveToNext()) predio(c) else null }.toList() }
    }

    fun rutas(): List<String> = readableDatabase.rawQuery("select distinct ruta from padron order by ruta", null)
        .use { c -> generateSequence { if (c.moveToNext()) c.getString(0) else null }.toList() }

    fun predio(codigo: String): Predio? = readableDatabase.rawQuery(
        "select p.*, 0 as leida from padron p where codigo = ?", arrayOf(codigo)).use { if (it.moveToFirst()) predio(it) else null }

    fun totales(): Triple<Int, Int, Int> {
        val db = readableDatabase
        val total = db.rawQuery("select count(*) from padron", null).use { it.moveToFirst(); it.getInt(0) }
        val leidas = db.rawQuery("select count(distinct l.codigo) from lectura l join padron p on p.codigo = l.codigo and p.periodo = l.periodo", null).use { it.moveToFirst(); it.getInt(0) }
        val pendientes = db.rawQuery("select count(*) from lectura where enviada = 0", null).use { it.moveToFirst(); it.getInt(0) }
        return Triple(total, leidas, pendientes)
    }

    fun guardar(l: LecturaLocal) {
        writableDatabase.insertWithOnConflict("lectura", null, ContentValues().apply {
            put("id_local", l.idLocal); put("periodo", l.periodo); put("codigo", l.codigo)
            put("lectura_actual", l.lecturaActual); put("novedad", l.novedad); put("observacion", l.observacion)
            put("latitud", l.latitud); put("longitud", l.longitud); put("foto_local", l.fotoLocal)
            put("foto_remota", l.fotoRemota); put("tomada_en", l.tomadaEn); put("enviada", if (l.enviada) 1 else 0)
            put("error", l.error)
        }, SQLiteDatabase.CONFLICT_REPLACE)
    }

    fun ultimaLectura(periodo: String, codigo: String): LecturaLocal? = readableDatabase.rawQuery(
        "select * from lectura where periodo=? and codigo=? order by tomada_en desc limit 1", arrayOf(periodo, codigo))
        .use { if (it.moveToFirst()) lectura(it) else null }

    fun pendientes(): List<LecturaLocal> = readableDatabase.rawQuery(
        "select * from lectura where enviada = 0 order by tomada_en", null)
        .use { c -> generateSequence { if (c.moveToNext()) lectura(c) else null }.toList() }

    private fun Cursor.str(n: String) = getString(getColumnIndexOrThrow(n))
    private fun Cursor.intOrNull(n: String) = getColumnIndexOrThrow(n).let { if (isNull(it)) null else getInt(it) }
    private fun Cursor.dblOrNull(n: String) = getColumnIndexOrThrow(n).let { if (isNull(it)) null else getDouble(it) }

    private fun predio(c: Cursor) = Predio(c.str("periodo"), c.str("codigo"), c.str("nombre"), c.str("direccion"),
        c.str("barrio") ?: "", c.str("ruta") ?: "", c.intOrNull("orden") ?: 0, c.str("medidor"),
        c.intOrNull("lectura_anterior"), c.intOrNull("promedio") ?: 0, c.dblOrNull("latitud"),
        c.dblOrNull("longitud"), (c.intOrNull("leida") ?: 0) == 1)

    private fun lectura(c: Cursor) = LecturaLocal(c.str("id_local"), c.str("periodo"), c.str("codigo"),
        c.intOrNull("lectura_actual"), c.str("novedad"), c.str("observacion") ?: "", c.dblOrNull("latitud"),
        c.dblOrNull("longitud"), c.str("foto_local"), c.str("foto_remota"), c.str("tomada_en"),
        (c.intOrNull("enviada") ?: 0) == 1, c.str("error"))
}
