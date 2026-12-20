package com.akfree;

import android.app.Application;
import android.content.Context;

import java.lang.reflect.Method;

/**
 * Anti-detect: stop the vendor's Firebase telemetry from fingerprinting this
 * repackaged install. Pure reflection, so a renamed/missing Firebase class
 * never crashes the app. Called once from MainApp.<clinit>.
 */
public final class NoTelemetry {
    private NoTelemetry() {}

    public static void disable() {
        try {
            Context ctx = currentApplication();
            if (ctx == null) return;
            setAnalyticsOff(ctx);
            setCrashlyticsOff();
            setRemoteConfigQuiet();
            setMessagingOff(ctx);
        } catch (Throwable ignored) {
            // telemetry is best-effort; never let it break startup
        }
    }

    private static Context currentApplication() {
        try {
            Class<?> at = Class.forName("android.app.ActivityThread");
            Method m = at.getMethod("currentApplication");
            Object app = m.invoke(null);
            return app instanceof Application ? (Application) app : null;
        } catch (Throwable t) {
            return null;
        }
    }

    private static void setAnalyticsOff(Context ctx) {
        try {
            Class<?> fa = Class.forName("com.google.firebase.analytics.FirebaseAnalytics");
            Object inst = fa.getMethod("getInstance", Context.class).invoke(null, ctx);
            fa.getMethod("setAnalyticsCollectionEnabled", boolean.class)
                    .invoke(inst, Boolean.FALSE);
        } catch (Throwable ignored) {}
    }

    private static void setCrashlyticsOff() {
        try {
            Class<?> cr = Class.forName("com.google.firebase.crashlytics.FirebaseCrashlytics");
            Object inst = cr.getMethod("getInstance").invoke(null);
            cr.getMethod("setCrashlyticsCollectionEnabled", boolean.class)
                    .invoke(inst, Boolean.FALSE);
        } catch (Throwable ignored) {}
    }

    private static void setRemoteConfigQuiet() {
        try {
            Class<?> rc = Class.forName("com.google.firebase.remoteconfig.FirebaseRemoteConfig");
            Object inst = rc.getMethod("getInstance").invoke(null);
            // 30 days: the vendor cannot push a kill-switch / version gate
            rc.getMethod("setConfigSettingsMinimumFetchIntervalInSeconds", long.class)
                    .invoke(inst, Long.valueOf(2592000L));
        } catch (Throwable ignored) {}
    }

    private static void setMessagingOff(Context ctx) {
        try {
            Class<?> fm = Class.forName("com.google.firebase.messaging.FirebaseMessaging");
            Object inst = fm.getMethod("getInstance").invoke(null);
            fm.getMethod("deleteToken").invoke(inst);
        } catch (Throwable ignored) {}
    }
}
