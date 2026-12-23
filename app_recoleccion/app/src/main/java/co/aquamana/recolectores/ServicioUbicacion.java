package co.aquamana.recolectores;

import android.Manifest;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.pm.ServiceInfo;
import android.location.Location;
import android.location.LocationListener;
import android.location.LocationManager;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.IBinder;
import android.os.Looper;
import android.os.PowerManager;

import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.List;
import java.util.Locale;

import org.json.JSONObject;

/**
 * Envía la ubicación del camión (conductor) o del empleado aunque la app esté cerrada o la pantalla apagada.
 * Es un servicio en primer plano: Android muestra una notificación fija mientras transmite.
 * Sin señal guarda los puntos (Cola) y los sube cuando vuelve la conexión. Si el administrador bloquea la cuenta,
 * le quita el camión o le cambia la clave, el servidor responde 401 y el servicio se detiene solo.
 */
public class ServicioUbicacion extends Service implements LocationListener {
    static final String CANAL = "transmision";
    static final int AVISO = 7;
    static final String ESTADO = "co.aquamana.recolectores.ESTADO";

    private LocationManager gps;
    private HandlerThread hilo;
    private Handler manejador;
    private PowerManager.WakeLock despierto;
    private long ultimoPunto = 0;
    static volatile String ultimoEnvio = "";

    static void iniciar(Context c) {
        Prefs.transmitiendo(c, true);
        Intent i = new Intent(c, ServicioUbicacion.class);
        if (Build.VERSION.SDK_INT >= 26) c.startForegroundService(i); else c.startService(i);
    }

    static void detener(Context c) {
        Prefs.transmitiendo(c, false);
        c.stopService(new Intent(c, ServicioUbicacion.class));
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        if (Prefs.token(this).isEmpty() || !Prefs.transmitiendo(this)) {
            stopSelf();
            return START_NOT_STICKY;
        }
        Notification n = aviso("Transmitiendo ubicación", textoEstado());
        if (Build.VERSION.SDK_INT >= 29) startForeground(AVISO, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_LOCATION);
        else startForeground(AVISO, n);
        if (gps == null) arrancar();
        return START_STICKY;  // si Android lo cierra por memoria, lo vuelve a abrir solo
    }

    private void arrancar() {
        PowerManager pm = (PowerManager) getSystemService(POWER_SERVICE);
        despierto = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "recolectores:transmision");
        despierto.acquire();
        hilo = new HandlerThread("envio");
        hilo.start();
        manejador = new Handler(hilo.getLooper());
        gps = (LocationManager) getSystemService(LOCATION_SERVICE);
        long ms = Prefs.intervalo(this) * 1000L;
        if (checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION) != PackageManager.PERMISSION_GRANTED) {
            detenerPorError("Falta el permiso de ubicación. Abra la app y actívelo.");
            return;
        }
        try {
            if (gps.getAllProviders().contains(LocationManager.GPS_PROVIDER))  // aunque esté apagado: empieza al encenderlo
                gps.requestLocationUpdates(LocationManager.GPS_PROVIDER, ms, 0, this, Looper.getMainLooper());
            if (gps.getAllProviders().contains(LocationManager.NETWORK_PROVIDER))
                gps.requestLocationUpdates(LocationManager.NETWORK_PROVIDER, ms, 0, this, Looper.getMainLooper());
        } catch (SecurityException e) {
            detenerPorError("Falta el permiso de ubicación.");
            return;
        }
        manejador.post(enviar);
    }

    @Override
    public void onLocationChanged(Location l) {
        long ahora = System.currentTimeMillis();
        // un punto por intervalo; descarta lecturas de red muy imprecisas si hay GPS reciente
        if (ahora - ultimoPunto < Prefs.intervalo(this) * 1000L - 1500) return;
        if (l.hasAccuracy() && l.getAccuracy() > 150 && LocationManager.NETWORK_PROVIDER.equals(l.getProvider())
                && ahora - ultimoPunto < 60000) return;
        ultimoPunto = ahora;
        Cola.agregar(this, l.getLatitude(), l.getLongitude(), ahora);
    }

    private final Runnable enviar = new Runnable() {
        @Override
        public void run() {
            try {
                List<String> pendientes = Cola.leer(ServicioUbicacion.this);
                if (!pendientes.isEmpty()) {
                    int n = Math.min(500, pendientes.size());
                    JSONObject datos = new JSONObject().put("puntos", Cola.lote(pendientes, n));
                    Api.Respuesta r = Api.llamar("POST", "/recoleccion/api/movil/ubicaciones/",
                            Prefs.token(ServicioUbicacion.this), datos);
                    if (r.codigo == 200) {
                        Cola.quitar(ServicioUbicacion.this, n);
                        ultimoEnvio = new SimpleDateFormat("hh:mm:ss a", Locale.getDefault()).format(new Date());
                    } else if (r.codigo == 401) {
                        Prefs.cerrarSesion(ServicioUbicacion.this);
                        Cola.vaciar(ServicioUbicacion.this);
                        detenerPorError(r.error());
                        return;
                    }
                    actualizarAviso();
                }
            } catch (Exception ignored) { }
            if (manejador != null) manejador.postDelayed(this, Prefs.intervalo(ServicioUbicacion.this) * 1000L);
        }
    };

    private String textoEstado() {
        String placa = Prefs.de(this).getString("placa", "");
        int p = Cola.cantidad(this);
        return (placa.isEmpty() ? "" : "Camión " + placa + " · ")
                + (ultimoEnvio.isEmpty() ? "esperando GPS" : "último envío " + ultimoEnvio)
                + (p > 1 ? " · " + p + " puntos sin enviar (sin señal)" : "");
    }

    private void actualizarAviso() {
        ((NotificationManager) getSystemService(NOTIFICATION_SERVICE))
                .notify(AVISO, aviso("Transmitiendo ubicación", textoEstado()));
        sendBroadcast(new Intent(ESTADO).setPackage(getPackageName()));
    }

    private Notification aviso(String titulo, String texto) {
        NotificationManager nm = (NotificationManager) getSystemService(NOTIFICATION_SERVICE);
        if (Build.VERSION.SDK_INT >= 26 && nm.getNotificationChannel(CANAL) == null) {
            NotificationChannel ch = new NotificationChannel(CANAL, "Transmisión de ubicación",
                    NotificationManager.IMPORTANCE_LOW);
            ch.setDescription("Aviso fijo mientras se envía la ubicación del camión o del empleado");
            nm.createNotificationChannel(ch);
        }
        PendingIntent abrir = PendingIntent.getActivity(this, 0, new Intent(this, PersonalActivity.class),
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        Notification.Builder b = Build.VERSION.SDK_INT >= 26 ? new Notification.Builder(this, CANAL)
                : new Notification.Builder(this);
        return b.setContentTitle(titulo).setContentText(texto).setSmallIcon(R.drawable.ic_notificacion)
                .setContentIntent(abrir).setOngoing(true).build();
    }

    private void detenerPorError(String motivo) {
        Prefs.transmitiendo(this, false);
        NotificationManager nm = (NotificationManager) getSystemService(NOTIFICATION_SERVICE);
        Notification n = aviso("Se detuvo el envío de ubicación", motivo);
        n.flags &= ~Notification.FLAG_ONGOING_EVENT;
        nm.notify(AVISO + 1, n);
        sendBroadcast(new Intent(ESTADO).setPackage(getPackageName()));
        stopSelf();
    }

    @Override
    public void onDestroy() {
        if (gps != null) gps.removeUpdates(this);
        if (manejador != null) manejador.removeCallbacksAndMessages(null);
        if (hilo != null) hilo.quitSafely();
        if (despierto != null && despierto.isHeld()) despierto.release();
        gps = null;
        manejador = null;
        super.onDestroy();
    }

    @Override public void onStatusChanged(String p, int s, Bundle b) { }
    @Override public void onProviderEnabled(String p) { }
    @Override public void onProviderDisabled(String p) { }
    @Override public IBinder onBind(Intent i) { return null; }
}
