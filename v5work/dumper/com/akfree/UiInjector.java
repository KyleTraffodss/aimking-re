package com.akfree;

/**
 * No-op stub: the floating AQ: SAFE/BIG button on APMainActivity was removed
 * because AutoQueue table selection is already available in the native in-game menu.
 */
public final class UiInjector {
    private UiInjector() {}

    public static void install() {
        // Intentionally empty: do not inject overlay button over the Auto-Play toggle.
    }
}
