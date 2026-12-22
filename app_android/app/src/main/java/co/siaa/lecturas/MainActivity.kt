package co.siaa.lecturas

import android.Manifest
import android.annotation.SuppressLint
import android.content.Context
import android.content.pm.PackageManager
import android.graphics.BitmapFactory
import android.location.Location
import android.location.LocationManager
import android.net.ConnectivityManager
import android.net.Network
import android.net.Uri
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Image
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.content.ContextCompat
import androidx.core.content.FileProvider
import androidx.lifecycle.lifecycleScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File
import java.time.OffsetDateTime
import java.util.UUID
import kotlin.math.abs

val NOVEDADES = listOf(
    "NORMAL" to "Normal", "PREDIO_DESOCUPADO" to "Predio desocupado", "FUGA" to "Fuga visible",
    "SIN_ACCESO" to "Sin acceso al medidor", "MEDIDOR_DANADO" to "Medidor dañado / frenado",
    "MEDIDOR_ILEGIBLE" to "Medidor ilegible", "SIN_MEDIDOR" to "Sin medidor",
    "FRAUDE" to "Posible fraude / conexión ilegal",
)
val SIN_LECTURA = setOf("SIN_ACCESO", "MEDIDOR_DANADO", "MEDIDOR_ILEGIBLE", "SIN_MEDIDOR")

class MainActivity : ComponentActivity() {
    lateinit var db: Db
    lateinit var api: Supabase
    lateinit var sync: Sincronizador
    val estado = mutableStateOf("")
    val version = mutableIntStateOf(0)   // cambia para refrescar contadores

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        db = Db(this)
        api = Supabase(db)
        sync = Sincronizador(db, api, File(filesDir, "fotos").apply { mkdirs() })
        // Al recuperar la señal se envía lo pendiente
        getSystemService(ConnectivityManager::class.java).registerDefaultNetworkCallback(object :
            ConnectivityManager.NetworkCallback() {
            override fun onAvailable(network: Network) { enviar() }
        })
        lifecycleScope.launch { while (true) { enviar(); delay(120_000) } }
        setContent { MaterialTheme(colorScheme = lightColorScheme(primary = Color(0xFF0D6EFD))) { App(this) } }
    }

    fun enviar() = lifecycleScope.launch {
        val (n, err) = withContext(Dispatchers.IO) { sync.enviarPendientes() }
        estado.value = when {
            err != null -> "Sin conexión: las lecturas quedan guardadas en el celular"
            n > 0 -> "$n lectura(s) enviada(s)"
            else -> estado.value
        }
        version.intValue++
    }
}

@Composable
fun App(a: MainActivity) {
    var pantalla by remember { mutableStateOf(if (a.api.conectado) "lista" else "login") }
    var codigo by remember { mutableStateOf<String?>(null) }
    when (pantalla) {
        "login" -> Login(a) { pantalla = "lista" }
        "ajustes" -> Ajustes(a) { pantalla = if (a.api.conectado) "lista" else "login" }
        "registro" -> codigo?.let { Registro(a, it) { pantalla = "lista" } }
        else -> Lista(a, onAbrir = { codigo = it; pantalla = "registro" }, onAjustes = { pantalla = "ajustes" },
            onSalir = { a.api.salir(); pantalla = "login" })
    }
}

@Composable
fun Login(a: MainActivity, ok: () -> Unit) {
    var email by remember { mutableStateOf(a.api.email ?: "") }
    var clave by remember { mutableStateOf("") }
    var error by remember { mutableStateOf<String?>(null) }
    var cargando by remember { mutableStateOf(false) }
    val scope = rememberCoroutineScope()
    Column(Modifier.fillMaxSize().padding(24.dp), verticalArrangement = Arrangement.Center) {
        Text("SIAA Lecturas", fontSize = 28.sp, fontWeight = FontWeight.Bold, color = MaterialTheme.colorScheme.primary)
        Text("Toma de lecturas de medidores", color = Color.Gray)
        Spacer(Modifier.height(24.dp))
        OutlinedTextField(email, { email = it }, label = { Text("Correo del lector") }, singleLine = true,
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Email), modifier = Modifier.fillMaxWidth())
        OutlinedTextField(clave, { clave = it }, label = { Text("Contraseña") }, singleLine = true,
            visualTransformation = PasswordVisualTransformation(), modifier = Modifier.fillMaxWidth())
        error?.let { Text(it, color = MaterialTheme.colorScheme.error) }
        Spacer(Modifier.height(16.dp))
        Button(enabled = !cargando, modifier = Modifier.fillMaxWidth(), onClick = {
            cargando = true; error = null
            scope.launch {
                try {
                    withContext(Dispatchers.IO) {
                        a.api.ingresar(email.trim(), clave)
                        a.db.reemplazarPadron(a.api.descargarPadron())
                    }
                    ok()
                } catch (e: Exception) { error = e.message ?: "No se pudo ingresar (¿hay internet?)" }
                cargando = false
            }
        }) { Text(if (cargando) "Ingresando..." else "Ingresar") }
        Text("El primer ingreso necesita internet para descargar el padrón. Después la app funciona sin señal.",
            fontSize = 12.sp, color = Color.Gray, modifier = Modifier.padding(top = 12.dp))
        Text("Creado por ERAsoft · Edwin Ramírez", fontSize = 12.sp, color = Color.Gray,
            modifier = Modifier.padding(top = 24.dp))
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun Lista(a: MainActivity, onAbrir: (String) -> Unit, onAjustes: () -> Unit, onSalir: () -> Unit) {
    var texto by remember { mutableStateOf("") }
    var ruta by remember { mutableStateOf<String?>(null) }
    var soloPendientes by remember { mutableStateOf(false) }
    var menuRutas by remember { mutableStateOf(false) }
    var descargando by remember { mutableStateOf(false) }
    val scope = rememberCoroutineScope()
    val v = a.version.intValue
    val predios = remember(texto, ruta, soloPendientes, v, descargando) { a.db.buscar(texto, ruta, soloPendientes) }
    val (total, leidas, pendientes) = remember(v, descargando) { a.db.totales() }
    val rutas = remember(v, descargando) { a.db.rutas() }
    Scaffold(topBar = {
        TopAppBar(title = { Column { Text("Lecturas", fontWeight = FontWeight.Bold)
            Text("$leidas de $total leídos · $pendientes por enviar", fontSize = 12.sp) } },
            actions = {
                IconButton(onClick = {
                    descargando = true
                    scope.launch {
                        try { withContext(Dispatchers.IO) { a.db.reemplazarPadron(a.api.descargarPadron()) }
                            a.estado.value = "Padrón actualizado" }
                        catch (e: Exception) { a.estado.value = "Sin conexión: se usa el padrón guardado" }
                        a.enviar(); descargando = false
                    }
                }) { Icon(Icons.Default.Sync, "Sincronizar") }
                IconButton(onClick = onAjustes) { Icon(Icons.Default.Settings, "Ajustes") }
                IconButton(onClick = onSalir) { Icon(Icons.Default.Logout, "Salir") }
            })
    }) { pad ->
        Column(Modifier.padding(pad).padding(horizontal = 12.dp)) {
            if (a.estado.value.isNotBlank()) Text(a.estado.value, fontSize = 13.sp, color = Color(0xFF555555))
            OutlinedTextField(texto, { texto = it }, leadingIcon = { Icon(Icons.Default.Search, null) },
                label = { Text("Buscar por código, nombre, dirección o medidor") }, singleLine = true,
                modifier = Modifier.fillMaxWidth())
            Row(verticalAlignment = Alignment.CenterVertically) {
                Box {
                    AssistChip(onClick = { menuRutas = true }, label = { Text(ruta?.let { "Ruta $it" } ?: "Todas las rutas") })
                    DropdownMenu(menuRutas, { menuRutas = false }) {
                        DropdownMenuItem({ Text("Todas las rutas") }, { ruta = null; menuRutas = false })
                        rutas.forEach { r -> DropdownMenuItem({ Text("Ruta $r") }, { ruta = r; menuRutas = false }) }
                    }
                }
                Spacer(Modifier.width(8.dp))
                FilterChip(soloPendientes, { soloPendientes = !soloPendientes }, { Text("Solo sin leer") })
            }
            LazyColumn {
                items(predios, key = { it.codigo }) { p ->
                    Card(Modifier.fillMaxWidth().padding(vertical = 4.dp).clickable { onAbrir(p.codigo) }) {
                        Row(Modifier.padding(12.dp), verticalAlignment = Alignment.CenterVertically) {
                            Column(Modifier.weight(1f)) {
                                Text("${p.codigo} · ${p.nombre}", fontWeight = FontWeight.SemiBold)
                                Text(p.direccion + if (p.barrio.isNotBlank()) " · ${p.barrio}" else "", fontSize = 13.sp)
                                Text("Ruta ${p.ruta} #${p.orden} · Medidor ${p.medidor ?: "—"} · Anterior ${p.lecturaAnterior ?: "—"}",
                                    fontSize = 12.sp, color = Color.Gray)
                            }
                            if (p.leida) Icon(Icons.Default.CheckCircle, "Leído", tint = Color(0xFF198754))
                        }
                    }
                }
            }
        }
    }
}

@SuppressLint("MissingPermission")
fun ubicacion(ctx: Context): Location? {
    if (ContextCompat.checkSelfPermission(ctx, Manifest.permission.ACCESS_FINE_LOCATION) != PackageManager.PERMISSION_GRANTED &&
        ContextCompat.checkSelfPermission(ctx, Manifest.permission.ACCESS_COARSE_LOCATION) != PackageManager.PERMISSION_GRANTED) return null
    val lm = ctx.getSystemService(LocationManager::class.java)
    return listOf(LocationManager.GPS_PROVIDER, LocationManager.NETWORK_PROVIDER)
        .mapNotNull { runCatching { lm.getLastKnownLocation(it) }.getOrNull() }.maxByOrNull { it.time }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun Registro(a: MainActivity, codigo: String, volver: () -> Unit) {
    BackHandler { volver() }
    val p = remember { a.db.predio(codigo) } ?: run { volver(); return }
    val previa = remember { a.db.ultimaLectura(p.periodo, p.codigo) }
    var valor by remember { mutableStateOf(previa?.lecturaActual?.toString() ?: "") }
    var novedad by remember { mutableStateOf(previa?.novedad ?: "NORMAL") }
    var obs by remember { mutableStateOf(previa?.observacion ?: "") }
    var fotoNombre by remember { mutableStateOf(previa?.fotoLocal) }
    var menu by remember { mutableStateOf(false) }
    var confirmar by remember { mutableStateOf<String?>(null) }
    val ctx = a
    val fotoArchivo = remember { File(File(a.filesDir, "fotos"), "${p.codigo}_${System.currentTimeMillis()}.jpg") }
    val camara = rememberLauncherForActivityResult(ActivityResultContracts.TakePicture()) { ok ->
        if (ok) fotoNombre = fotoArchivo.name
    }
    val permisos = rememberLauncherForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) { }
    LaunchedEffect(Unit) {
        permisos.launch(arrayOf(Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION,
            Manifest.permission.CAMERA))
    }
    val lectura = valor.toIntOrNull()
    val consumo = if (lectura != null && p.lecturaAnterior != null) lectura - p.lecturaAnterior else null
    val desviacion = if (consumo != null && p.promedio > 0) abs(consumo - p.promedio) * 100 / p.promedio else 0

    fun guardar() {
        val loc = ubicacion(ctx)
        a.db.guardar(LecturaLocal(previa?.takeIf { !it.enviada }?.idLocal ?: UUID.randomUUID().toString(), p.periodo,
            p.codigo, if (novedad in SIN_LECTURA) null else lectura, novedad, obs.trim(), loc?.latitude,
            loc?.longitude, fotoNombre, null, OffsetDateTime.now().toString(), false, null))
        a.estado.value = "Lectura de ${p.codigo} guardada"
        a.enviar()
        volver()
    }

    Scaffold(topBar = { TopAppBar(title = { Text("${p.codigo} · ${p.nombre}") },
        navigationIcon = { IconButton(onClick = volver) { Icon(Icons.Default.ArrowBack, "Volver") } }) }) { pad ->
        Column(Modifier.padding(pad).padding(16.dp).verticalScroll(rememberScrollState())) {
            Text(p.direccion, fontWeight = FontWeight.SemiBold)
            Text("Ruta ${p.ruta} #${p.orden} · Medidor ${p.medidor ?: "sin medidor"}", color = Color.Gray)
            Spacer(Modifier.height(12.dp))
            Row {
                Dato("Lectura anterior", p.lecturaAnterior?.toString() ?: "—", Modifier.weight(1f))
                Dato("Promedio", "${p.promedio} m³", Modifier.weight(1f))
                Dato("Consumo", consumo?.let { "$it m³" } ?: "—", Modifier.weight(1f),
                    if (consumo != null && (consumo < 0 || desviacion > 35)) Color(0xFFDC3545) else Color.Unspecified)
            }
            Spacer(Modifier.height(12.dp))
            Box {
                OutlinedTextField(NOVEDADES.first { it.first == novedad }.second, {}, readOnly = true,
                    label = { Text("Novedad") }, modifier = Modifier.fillMaxWidth(),
                    trailingIcon = { IconButton(onClick = { menu = true }) { Icon(Icons.Default.ArrowDropDown, null) } })
                DropdownMenu(menu, { menu = false }) {
                    NOVEDADES.forEach { (k, n) -> DropdownMenuItem({ Text(n) }, { novedad = k; menu = false }) }
                }
            }
            if (novedad !in SIN_LECTURA) {
                OutlinedTextField(valor, { valor = it.filter(Char::isDigit) }, label = { Text("Lectura actual") },
                    singleLine = true, textStyle = LocalTextStyle.current.copy(fontSize = 28.sp),
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number), modifier = Modifier.fillMaxWidth())
            }
            OutlinedTextField(obs, { obs = it }, label = { Text("Observación") }, modifier = Modifier.fillMaxWidth())
            Spacer(Modifier.height(8.dp))
            OutlinedButton(onClick = {
                val uri: Uri = FileProvider.getUriForFile(ctx, "${ctx.packageName}.fotos", fotoArchivo)
                camara.launch(uri)
            }) { Icon(Icons.Default.PhotoCamera, null); Text(if (fotoNombre == null) " Tomar foto del medidor" else " Repetir foto") }
            fotoNombre?.let { n ->
                val bmp = remember(n) { BitmapFactory.decodeFile(File(File(a.filesDir, "fotos"), n).path, BitmapFactory.Options().apply { inSampleSize = 4 }) }
                bmp?.let { Image(it.asImageBitmap(), "Foto", Modifier.fillMaxWidth().height(200.dp).padding(top = 8.dp)) }
            }
            previa?.error?.let { Text("Rechazada por el servidor: $it", color = MaterialTheme.colorScheme.error) }
            Spacer(Modifier.height(16.dp))
            Button(modifier = Modifier.fillMaxWidth(), onClick = {
                when {
                    novedad !in SIN_LECTURA && lectura == null -> confirmar = "Escriba la lectura actual."
                    consumo != null && consumo < 0 -> confirmar = "La lectura es menor que la anterior (consumo $consumo m³). ¿Guardar de todas formas?"
                    desviacion > 35 -> confirmar = "El consumo ($consumo m³) se desvía $desviacion% del promedio (${p.promedio} m³). Verifique la lectura. ¿Guardar?"
                    else -> guardar()
                }
            }) { Text("Guardar lectura") }
        }
    }
    confirmar?.let { msg ->
        AlertDialog(onDismissRequest = { confirmar = null }, text = { Text(msg) },
            confirmButton = { if (lectura != null || novedad in SIN_LECTURA) TextButton({ confirmar = null; guardar() }) { Text("Guardar") } },
            dismissButton = { TextButton({ confirmar = null }) { Text("Revisar") } })
    }
}

@Composable
fun Dato(titulo: String, valor: String, modifier: Modifier, color: Color = Color.Unspecified) {
    Column(modifier) { Text(titulo, fontSize = 12.sp, color = Color.Gray); Text(valor, fontSize = 20.sp, fontWeight = FontWeight.Bold, color = color) }
}

@Composable
fun Ajustes(a: MainActivity, volver: () -> Unit) {
    BackHandler { volver() }
    var url by remember { mutableStateOf(a.api.url) }
    var key by remember { mutableStateOf(a.db.ajuste("key") ?: BuildConfig.SUPABASE_KEY) }
    var bucket by remember { mutableStateOf(a.api.bucket) }
    Column(Modifier.fillMaxSize().padding(24.dp)) {
        Text("Configuración", fontSize = 22.sp, fontWeight = FontWeight.Bold)
        OutlinedTextField(url, { url = it }, label = { Text("URL de Supabase") }, modifier = Modifier.fillMaxWidth())
        OutlinedTextField(key, { key = it }, label = { Text("Clave publishable") }, modifier = Modifier.fillMaxWidth())
        OutlinedTextField(bucket, { bucket = it }, label = { Text("Bucket de fotos") }, modifier = Modifier.fillMaxWidth())
        Spacer(Modifier.height(12.dp))
        Button(onClick = {
            a.db.ponerAjuste("url", url.trim()); a.db.ponerAjuste("key", key.trim()); a.db.ponerAjuste("bucket", bucket.trim())
            volver()
        }) { Text("Guardar") }
    }
}
