package com.akfree;

import android.content.Context;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.text.TextUtils;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewGroup;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.RadioButton;
import android.widget.RadioGroup;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;
import java.lang.reflect.Method;
import java.util.ArrayList;
import java.util.List;

/**
 * Injects a dedicated 4th sidebar tab ("Stealth") and full scrollable dashboard into
 * 8BP's native in-game AutoQueue menu (com.xyz.line.AutoQueueLayout / line_view_autoqueue.xml).
 *
 * Layout & anti-overlap guarantees:
 *  - Leaves native Panel 0 (Coin Limit), Panel 1 (Table Choice), and Panel 2 (Rewards) 100% untouched.
 *  - Adds a non-RadioButton tab item at the end of the left vertical RadioGroup (below Rewards)
 *    so native RadioGroup.OnCheckedChangeListener never sees an unknown ID.
 *  - Adds an opaque dedicated stealthPanel at the end of ScrollView's FrameLayout and guards
 *    against native panels re-appearing while Stealth tab is active.
 *  - Handles re-tapping an already-checked native RadioButton via OnTouchListener (returns false).
 */
public final class InGameStealthUi {
    private static final String TAG_TAB = "akfree_stealth_tab_v19";
    private static final String TAG_PANEL = "akfree_stealth_panel_v19";

    // Verified res IDs from line_view_account.xml (vendor reseller/Telegram links only; Table Choice stays 100% visible)
    private static final int ID_ACC_LINKS_TAB   = 0x7f0a0033;   // Vendor "Links" tab (Resellers / Telegram)
    private static final int ID_ACC_RESELLERS   = 0x7f0a0301;   // Official Resellers button
    private static final int ID_ACC_TELEGRAM    = 0x7f0a0304;   // Telegram Channel button

    private static final int[] SESSION_CAPS = new int[] { 0, 6, 9, 12 };
    private static final int[] DAILY_CAPS = new int[] { 0, 20, 30, 50 };
    private static final int[][] BREAK_RANGES = new int[][] { {0, 0}, {10, 20}, {15, 30}, {20, 40} };
    private static final long[] PROFIT_CAPS = new long[] { 0L, 50_000L, 200_000L, 500_000L, 1_000_000L, 5_000_000L };
    private static final int[] STOP_LOSS_PCTS = new int[] { 0, 15, 25, 40 };
    private static final int[] ANTI_STREAK_CAPS = new int[] { 0, 3, 4, 5, 6 };
    private static final int[] RISK_CAPS = new int[] { 6, 12, 20, 35, 50, -50, -65, -75, 0 };

    // Palette matched to AimKing's dark/gold in-game AutoQueue panel
    private static final int COL_PANEL_BG = 0xFF0E131B;
    private static final int COL_CARD_BG = 0xFF151B26;
    private static final int COL_CARD_BORDER = 0xFF4A3E20;
    private static final int COL_GOLD = 0xFFE6C265;
    private static final int COL_TEXT_PRI = 0xFFECEFF4;
    private static final int COL_TEXT_MUTED = 0xFF9AA4B2;
    private static final int COL_PILL_OFF_BG = 0xFF1E2533;
    private static final int COL_PILL_OFF_BD = 0xFF3A4458;
    private static final int COL_PILL_ON_BG = 0xFF2B2413;
    private static final int COL_PILL_ON_BD = 0xFFD4AF37;
    private static final int COL_GREEN_BG = 0xFF163022;
    private static final int COL_GREEN_BD = 0xFF43A047;
    private static final int COL_GREEN_TXT = 0xFF81C784;
    private static final int COL_AMBER_BG = 0xFF382911;
    private static final int COL_AMBER_BD = 0xFFFFA726;
    private static final int COL_AMBER_TXT = 0xFFFFCC80;

    // Cached reflection handles for Humanizer (classes.dex) — resolved once, zero per-refresh lookup
    private static volatile boolean humResolved = false;
    private static Method mHumSummary = null;
    private static Method mHumActiveSlot = null;
    private static Method mHumSwitchSlot = null;
    private static Method mHumRotate = null;
    private static Method mHumBindReal = null;

    private InGameStealthUi() {}

    /** Entrypoint invoked from com.xyz.line.AutoQueueLayout.<init>(Context, AttributeSet). */
    public static void attach(final ViewGroup autoQueueRoot) {
        if (autoQueueRoot == null) return;
        try {
            autoQueueRoot.post(new Runnable() {
                public void run() {
                    attachNow(autoQueueRoot, 0);
                }
            });
        } catch (Throwable ignored) {}
    }

    private static void attachNow(final ViewGroup root, final int attempt) {
        try {
            if (root == null) return;
            if (root.findViewWithTag(TAG_PANEL) != null) return;

            final ScrollView sv = findFirstScrollView(root);
            if (sv == null || sv.getChildCount() == 0) {
                if (attempt < 10) {
                    root.postDelayed(new Runnable() {
                        public void run() { attachNow(root, attempt + 1); }
                    }, 150L);
                }
                return;
            }

            // Locate vertical sidebar RadioGroup robustly (by sibling of ScrollView OR by RadioButton text)
            RadioGroup leftSidebar = findSiblingVerticalRadioGroup(sv);
            if (leftSidebar == null) {
                leftSidebar = findSidebarRadioGroupRecursive(root);
            }
            View svChild = sv.getChildAt(0);
            if (!(svChild instanceof FrameLayout)) return;
            final FrameLayout contentFrame = (FrameLayout) svChild;

            final List<View> nativePanels = new ArrayList<View>(4);
            for (int i = 0; i < contentFrame.getChildCount(); i++) {
                View ch = contentFrame.getChildAt(i);
                if (!TAG_PANEL.equals(ch.getTag())) {
                    nativePanels.add(ch);
                }
            }
            if (nativePanels.isEmpty()) return;

            final Context ctx = root.getContext();
            StealthConfig.reload(true);

            final List<Runnable> refreshers = new ArrayList<Runnable>(6);
            final Runnable refreshAll = new Runnable() {
                public void run() {
                    for (int i = 0; i < refreshers.size(); i++) {
                        try { refreshers.get(i).run(); } catch (Throwable ignored) {}
                    }
                }
            };

            final LinearLayout stealthPanel = buildStealthPage(ctx, refreshers, refreshAll);
            stealthPanel.setTag(TAG_PANEL);
            stealthPanel.setVisibility(View.GONE);
            FrameLayout.LayoutParams panelLp = new FrameLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            contentFrame.addView(stealthPanel, panelLp);

            final View addedTab;
            if (leftSidebar != null) {
                addedTab = wireDedicatedSidebarTab(root, leftSidebar, sv, contentFrame, nativePanels, stealthPanel, ctx, refreshAll);
            } else {
                addedTab = null;
                if (nativePanels.get(0) instanceof ViewGroup) {
                    contentFrame.removeView(stealthPanel);
                    stealthPanel.setVisibility(View.VISIBLE);
                    ((ViewGroup) nativePanels.get(0)).addView(stealthPanel);
                }
            }

            refreshers.add(new Runnable() {
                public void run() {
                    hideUnusedNativeControls(root);
                    if (addedTab instanceof TextView) {
                        String st = AqTuner.getStatusText();
                        boolean paused = !"READY".equals(st);
                        TextView tv = (TextView) addedTab;
                        tv.setText(paused ? "Stealth !" : "Stealth");
                        tv.setTextColor(paused ? COL_AMBER_TXT : COL_GOLD);
                    }
                }
            });
            refreshAll.run();

            final RadioGroup diagSidebar = leftSidebar;
            final int[] fitAttempts = new int[] { 0 };
            root.addOnLayoutChangeListener(new View.OnLayoutChangeListener() {
                public void onLayoutChange(View v, int l, int t, int r, int b, int ol, int ot, int orr, int ob) {
                    int rw = r - l;
                    int rh = b - t;
                    if (rw <= 0 || rh <= 0 || root.getVisibility() != View.VISIBLE) return;

                    // Dynamically ensure all 4 sidebar tabs fit inside leftSidebar height without bottom clipping
                    if (fitAttempts[0] < 3 && diagSidebar != null && addedTab != null && diagSidebar.getHeight() > 0) {
                        int sh = diagSidebar.getHeight();
                        int padV = diagSidebar.getPaddingTop() + diagSidebar.getPaddingBottom();
                        int avail = sh - padV;
                        int n = diagSidebar.getChildCount();
                        if (n >= 4 && (addedTab.getBottom() > sh || addedTab.getHeight() < dp(ctx, 18))) {
                            fitAttempts[0]++;
                            int margin = dp(ctx, 3);
                            int eachH = Math.max(dp(ctx, 20), (avail - margin * n) / n);
                            diagSidebar.setPadding(
                                    diagSidebar.getPaddingLeft(), dp(ctx, 4),
                                    diagSidebar.getPaddingRight(), dp(ctx, 4));
                            for (int i = 0; i < n; i++) {
                                View c = diagSidebar.getChildAt(i);
                                ViewGroup.LayoutParams clp = c.getLayoutParams();
                                if (clp != null) {
                                    clp.height = eachH;
                                    if (clp instanceof ViewGroup.MarginLayoutParams) {
                                        ((ViewGroup.MarginLayoutParams) clp).topMargin = 0;
                                        ((ViewGroup.MarginLayoutParams) clp).bottomMargin = margin;
                                    }
                                    c.setLayoutParams(clp);
                                }
                            }
                            diagSidebar.requestLayout();
                        }
                    }
                }
            });

            try {
                root.getViewTreeObserver().addOnWindowFocusChangeListener(
                        new android.view.ViewTreeObserver.OnWindowFocusChangeListener() {
                            public void onWindowFocusChanged(boolean hasFocus) {
                                if (hasFocus) {
                                    StealthConfig.reload(true);
                                    refreshAll.run();
                                }
                            }
                        });
            } catch (Throwable ignored) {}
        } catch (Throwable ignored) {}
    }

    private static View wireDedicatedSidebarTab(
            final ViewGroup root,
            final RadioGroup leftSidebar,
            final ScrollView sv,
            final FrameLayout contentFrame,
            final List<View> nativePanels,
            final LinearLayout stealthPanel,
            final Context ctx,
            final Runnable refreshAll) {

        final List<RadioButton> nativeTabs = new ArrayList<RadioButton>(4);
        for (int i = 0; i < leftSidebar.getChildCount(); i++) {
            View ch = leftSidebar.getChildAt(i);
            if (ch instanceof RadioButton) {
                nativeTabs.add((RadioButton) ch);
            }
        }

        // Match native RadioButton height & margins using proper RadioGroup.LayoutParams
        int tabHeight = dp(ctx, 34);
        int tabBottomMargin = dp(ctx, 4);
        if (!nativeTabs.isEmpty()) {
            ViewGroup.LayoutParams refLp = nativeTabs.get(0).getLayoutParams();
            if (refLp != null && refLp.height > 0) {
                tabHeight = refLp.height;
            }
            if (refLp instanceof ViewGroup.MarginLayoutParams) {
                int bm = ((ViewGroup.MarginLayoutParams) refLp).bottomMargin;
                if (bm > 0) tabBottomMargin = bm;
            }
        }

        final boolean[] stealthActive = new boolean[] { false };
        final Runnable[] liveTickerHolder = new Runnable[1];
        liveTickerHolder[0] = new Runnable() {
            public void run() {
                if (!stealthActive[0] || stealthPanel.getVisibility() != View.VISIBLE || !stealthPanel.isShown()) {
                    return;
                }
                refreshAll.run();
                stealthPanel.postDelayed(liveTickerHolder[0], 1000L);
            }
        };

        final Runnable onMenuShown = new Runnable() {
            public void run() {
                long now = System.currentTimeMillis();
                StealthConfig.reloadIfDiskChanged(now);
                SmartAutoQueueBrain.reloadIfDiskChanged(now);
                refreshAll.run();
                if (stealthActive[0] && stealthPanel.getVisibility() == View.VISIBLE) {
                    stealthPanel.removeCallbacks(liveTickerHolder[0]);
                    stealthPanel.postDelayed(liveTickerHolder[0], 1000L);
                }
            }
        };

        // Direct single TextView (non-RadioButton) inside RadioGroup — automatically refreshes status & restarts
        // live 1s countdown whenever AimKing's floating overlay menu is reopened (even if already on Stealth tab!)
        final TextView tabBtn = new TextView(ctx) {
            @Override
            protected void onVisibilityChanged(View changedView, int visibility) {
                super.onVisibilityChanged(changedView, visibility);
                if (visibility == View.VISIBLE) {
                    post(onMenuShown);
                }
            }

            @Override
            protected void onWindowVisibilityChanged(int visibility) {
                super.onWindowVisibilityChanged(visibility);
                if (visibility == View.VISIBLE) {
                    post(onMenuShown);
                }
            }

            @Override
            protected void onAttachedToWindow() {
                super.onAttachedToWindow();
                post(onMenuShown);
            }
        };
        tabBtn.setTag(TAG_TAB);
        tabBtn.setText("Stealth");
        tabBtn.setTextSize(12.5f);
        tabBtn.setTypeface(Typeface.DEFAULT_BOLD);
        tabBtn.setGravity(Gravity.CENTER_VERTICAL | Gravity.LEFT);
        tabBtn.setSingleLine(true);
        tabBtn.setEllipsize(TextUtils.TruncateAt.END);
        tabBtn.setIncludeFontPadding(false);
        tabBtn.setClickable(true);
        tabBtn.setFocusable(true);
        tabBtn.setPadding(dp(ctx, 10), 0, dp(ctx, 6), 0);
        RadioGroup.LayoutParams tabLp = new RadioGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, tabHeight);
        tabLp.bottomMargin = tabBottomMargin;
        tabBtn.setLayoutParams(tabLp);

        final Runnable updateTabStyle = new Runnable() {
            public void run() {
                boolean on = stealthActive[0];
                boolean paused = !"READY".equals(AqTuner.getStatusText());
                if (on) {
                    tabBtn.setBackground(roundBox(ctx, COL_PILL_ON_BG, COL_PILL_ON_BD, 8, 1));
                } else {
                    tabBtn.setBackground(roundBox(ctx, COL_CARD_BG, COL_CARD_BORDER, 8, 1));
                }
                tabBtn.setText(paused ? "Stealth !" : "Stealth");
                tabBtn.setTextColor(paused ? COL_AMBER_TXT : COL_GOLD);
                for (int i = 0; i < nativeTabs.size(); i++) {
                    nativeTabs.get(i).setAlpha(on ? 0.55f : 1.0f);
                }
            }
        };
        updateTabStyle.run();

        tabBtn.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                stealthActive[0] = true;
                for (int i = 0; i < nativePanels.size(); i++) {
                    nativePanels.get(i).setVisibility(View.GONE);
                }
                stealthPanel.setVisibility(View.VISIBLE);
                stealthPanel.bringToFront();
                sv.scrollTo(0, 0);
                updateTabStyle.run();
                StealthConfig.reload(true);
                refreshAll.run();
                stealthPanel.removeCallbacks(liveTickerHolder[0]);
                stealthPanel.postDelayed(liveTickerHolder[0], 1000L);
            }
        });

        // Attach non-consuming OnTouchListener to native RadioButtons so switching back never leaves a blank panel
        for (int i = 0; i < nativeTabs.size(); i++) {
            final int tabIdx = i;
            nativeTabs.get(i).setOnTouchListener(new View.OnTouchListener() {
                public boolean onTouch(View v, MotionEvent event) {
                    if (event.getAction() == MotionEvent.ACTION_UP && stealthActive[0]) {
                        stealthActive[0] = false;
                        stealthPanel.removeCallbacks(liveTickerHolder[0]);
                        stealthPanel.setVisibility(View.GONE);
                        updateTabStyle.run();
                        root.post(new Runnable() {
                            public void run() {
                                if (stealthActive[0]) return;
                                // If this RadioButton was already checked, RadioGroup skips onCheckedChanged: restore its panel
                                if (tabIdx < nativePanels.size()
                                        && nativePanels.get(tabIdx).getVisibility() != View.VISIBLE) {
                                    for (int k = 0; k < nativePanels.size(); k++) {
                                        nativePanels.get(k).setVisibility(k == tabIdx ? View.VISIBLE : View.GONE);
                                    }
                                    sv.scrollTo(0, 0);
                                }
                            }
                        });
                    }
                    return false;
                }
            });
        }

        // Prevent native panel visibility changes (e.g. Game Type click) from ever overlapping Stealth tab
        contentFrame.addOnLayoutChangeListener(new View.OnLayoutChangeListener() {
            public void onLayoutChange(View v, int l, int t, int r, int b, int ol, int ot, int orr, int ob) {
                hideUnusedNativeControls(root);
                if (!stealthActive[0]) return;
                for (int i = 0; i < nativePanels.size(); i++) {
                    if (nativePanels.get(i).getVisibility() == View.VISIBLE) {
                        nativePanels.get(i).setVisibility(View.GONE);
                    }
                }
                if (stealthPanel.getVisibility() != View.VISIBLE) {
                    stealthPanel.setVisibility(View.VISIBLE);
                }
            }
        });

        leftSidebar.addView(tabBtn);
        return tabBtn;
    }

    private static RadioGroup findSidebarRadioGroupRecursive(View v) {
        if (v instanceof RadioGroup) {
            RadioGroup rg = (RadioGroup) v;
            for (int i = 0; i < rg.getChildCount(); i++) {
                View ch = rg.getChildAt(i);
                if (ch instanceof RadioButton) {
                    CharSequence t = ((RadioButton) ch).getText();
                    if (t != null) {
                        String s = t.toString();
                        if (s.contains("Coin Limit") || s.contains("Table Choice") || s.contains("Rewards")) {
                            return rg;
                        }
                    }
                }
            }
        }
        if (v instanceof ViewGroup) {
            ViewGroup vg = (ViewGroup) v;
            for (int i = 0; i < vg.getChildCount(); i++) {
                RadioGroup found = findSidebarRadioGroupRecursive(vg.getChildAt(i));
                if (found != null) return found;
            }
        }
        return null;
    }

    private static RadioGroup findSiblingVerticalRadioGroup(ScrollView sv) {
        if (sv == null || !(sv.getParent() instanceof ViewGroup)) return null;
        ViewGroup parent = (ViewGroup) sv.getParent();
        for (int i = 0; i < parent.getChildCount(); i++) {
            View ch = parent.getChildAt(i);
            if (ch instanceof RadioGroup) {
                RadioGroup rg = (RadioGroup) ch;
                if (rg.getOrientation() == LinearLayout.VERTICAL) {
                    return rg;
                }
            }
        }
        return null;
    }

    /**
     * Cleanly hides vendor reseller/Telegram links in the Account tab without removing view IDs.
     * NEVER hides native Table Choice controls (0x7f0a0074 / 0x7f0a0084): after Clear Data, native
     * defaults to Highest Table with the table-checkbox list GONE until Random Tables is tapped.
     */
    private static void hideUnusedNativeControls(ViewGroup autoQueueRoot) {
        try {
            if (autoQueueRoot == null) return;
            // Hide vendor "Links" / Resellers / Telegram buttons in the sibling Account tab if mounted in the same root
            View top = autoQueueRoot.getRootView();
            if (top != null) {
                View linksTab = top.findViewById(ID_ACC_LINKS_TAB);
                if (linksTab != null && linksTab.getVisibility() != View.GONE) linksTab.setVisibility(View.GONE);
                View resBtn = top.findViewById(ID_ACC_RESELLERS);
                if (resBtn != null && resBtn.getVisibility() != View.GONE) resBtn.setVisibility(View.GONE);
                View tgBtn = top.findViewById(ID_ACC_TELEGRAM);
                if (tgBtn != null && tgBtn.getVisibility() != View.GONE) tgBtn.setVisibility(View.GONE);
            }
        } catch (Throwable ignored) {}
    }

    private static ScrollView findFirstScrollView(View v) {
        if (v instanceof ScrollView) return (ScrollView) v;
        if (v instanceof ViewGroup) {
            ViewGroup vg = (ViewGroup) v;
            for (int i = 0; i < vg.getChildCount(); i++) {
                ScrollView found = findFirstScrollView(vg.getChildAt(i));
                if (found != null) return found;
            }
        }
        return null;
    }

    private static LinearLayout buildStealthPage(final Context ctx, List<Runnable> refreshers, final Runnable refreshAll) {
        LinearLayout page = new LinearLayout(ctx);
        page.setOrientation(LinearLayout.VERTICAL);
        page.setBackgroundColor(COL_PANEL_BG);
        page.setClickable(true);
        int pad = dp(ctx, 8);
        page.setPadding(pad, dp(ctx, 6), pad, dp(ctx, 14));

        // === CARD 1: LIVE STATUS & TELEMETRY HUD ===
        LinearLayout c1 = cardBox(ctx, 0);
        LinearLayout hdr = row(ctx);
        TextView title1 = sectionTitle(ctx, "STEALTH PRO  (PERSISTENT)");
        hdr.addView(title1, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        final TextView badge = pillText(ctx, "READY", 9.5f);
        hdr.addView(badge);
        c1.addView(hdr);

        final TextView tvStat1 = mutedLine(ctx, 4);
        final TextView tvStat2 = mutedLine(ctx, 2);
        c1.addView(tvStat1);
        c1.addView(tvStat2);

        LinearLayout c1Actions = row(ctx);
        ((LinearLayout.LayoutParams) c1Actions.getLayoutParams()).topMargin = dp(ctx, 6);
        final TextView btnSafeTables = pillButton(ctx);
        final TextView btnResetBreak = pillButton(ctx);
        btnResetBreak.setText("Reset Break");
        stylePill(ctx, btnResetBreak, false);
        c1Actions.addView(btnSafeTables, rowBtnLp(ctx, 1.25f, 0));
        c1Actions.addView(btnResetBreak, rowBtnLp(ctx, 0.85f, 6));
        c1.addView(c1Actions);
        page.addView(c1);

        // === CARD 1B: APEX AUTOQUEUE AI & HUMAN STEALTH (v24) ===
        LinearLayout cSmart = cardBox(ctx, 8);
        cSmart.addView(sectionTitle(ctx, "APEX AI & HUMAN STEALTH  (v24)"));
        final TextView tvSmartHud = mutedLine(ctx, 3);
        final TextView tvUebaHud = mutedLine(ctx, 2);
        final TextView tvHumanHud = mutedLine(ctx, 2);
        cSmart.addView(tvSmartHud);
        cSmart.addView(tvUebaHud);
        cSmart.addView(tvHumanHud);

        LinearLayout smRow1 = row(ctx);
        ((LinearLayout.LayoutParams) smRow1.getLayoutParams()).topMargin = dp(ctx, 6);
        final TextView btnSmartAi = pillButton(ctx);
        final TextView btnBreakTrick = pillButton(ctx);
        final TextView btnBurnMode = pillButton(ctx);
        smRow1.addView(btnSmartAi, rowBtnLp(ctx, 0.95f, 0));
        smRow1.addView(btnBreakTrick, rowBtnLp(ctx, 1.05f, 5));
        smRow1.addView(btnBurnMode, rowBtnLp(ctx, 1.0f, 5));
        cSmart.addView(smRow1);

        LinearLayout smRowUeba = row(ctx);
        ((LinearLayout.LayoutParams) smRowUeba.getLayoutParams()).topMargin = dp(ctx, 6);
        final TextView btnWrGov = pillButton(ctx);
        final TextView btnPoolGuard = pillButton(ctx);
        final TextView btnWarmup = pillButton(ctx);
        smRowUeba.addView(btnWrGov, rowBtnLp(ctx, 1.0f, 0));
        smRowUeba.addView(btnPoolGuard, rowBtnLp(ctx, 1.05f, 5));
        smRowUeba.addView(btnWarmup, rowBtnLp(ctx, 0.95f, 5));
        cSmart.addView(smRowUeba);

        LinearLayout smRowHuman = row(ctx);
        ((LinearLayout.LayoutParams) smRowHuman.getLayoutParams()).topMargin = dp(ctx, 6);
        final TextView btnHumanAp = pillButton(ctx);
        final TextView btnNativeAp = pillButton(ctx);
        final TextView btnOverlay3d = pillButton(ctx);
        smRowHuman.addView(btnHumanAp, rowBtnLp(ctx, 1.0f, 0));
        smRowHuman.addView(btnNativeAp, rowBtnLp(ctx, 1.05f, 5));
        smRowHuman.addView(btnOverlay3d, rowBtnLp(ctx, 0.95f, 5));
        cSmart.addView(smRowHuman);

        LinearLayout smRow2 = row(ctx);
        ((LinearLayout.LayoutParams) smRow2.getLayoutParams()).topMargin = dp(ctx, 6);
        final TextView btnRiskCap = pillButton(ctx);
        final TextView btnResetBrain = pillButton(ctx);
        btnResetBrain.setText("Reset AI Brain");
        stylePill(ctx, btnResetBrain, false);
        smRow2.addView(btnRiskCap, rowBtnLp(ctx, 1.1f, 0));
        smRow2.addView(btnResetBrain, rowBtnLp(ctx, 0.9f, 6));
        cSmart.addView(smRow2);
        page.addView(cSmart);

        // === CARD 2: ACCOUNT VAULT & COHERENT DEVICE ID ===
        LinearLayout c2 = cardBox(ctx, 8);
        c2.addView(sectionTitle(ctx, "ACCOUNT VAULT & COHERENT ID"));
        final TextView tvIdentity = mutedLine(ctx, 3);
        c2.addView(tvIdentity);

        LinearLayout slotRow = row(ctx);
        ((LinearLayout.LayoutParams) slotRow.getLayoutParams()).topMargin = dp(ctx, 6);
        final TextView[] btnSlots = new TextView[3];
        for (int s = 0; s < 3; s++) {
            final int slotNum = s + 1;
            btnSlots[s] = pillButton(ctx);
            btnSlots[s].setText("Acc " + slotNum);
            slotRow.addView(btnSlots[s], rowBtnLp(ctx, 1f, s == 0 ? 0 : 5));
            btnSlots[s].setOnClickListener(new View.OnClickListener() {
                public void onClick(View v) {
                    String sum = callHumanizerSwitchSlot(ctx, slotNum);
                    // Switch to this slot's completely isolated Stealth config, AI brain, and stats
                    StealthConfig.setActiveSlot(slotNum);
                    SmartAutoQueueBrain.onSlotChanged();
                    AqTuner.onAccountSlotChanged();
                    refreshAll.run();
                    toast(ctx, "Switched " + sum + " (isolated brain & stats)");
                }
            });
        }
        c2.addView(slotRow);

        LinearLayout idRow = row(ctx);
        ((LinearLayout.LayoutParams) idRow.getLayoutParams()).topMargin = dp(ctx, 6);
        final TextView btnStableId = pillButton(ctx);
        final TextView btnBindReal = pillButton(ctx);
        final TextView btnRotateId = pillButton(ctx);
        btnBindReal.setText("Use Real ID");
        stylePill(ctx, btnBindReal, false);
        btnRotateId.setText("Rotate ID");
        stylePill(ctx, btnRotateId, false);
        idRow.addView(btnStableId, rowBtnLp(ctx, 1.05f, 0));
        idRow.addView(btnBindReal, rowBtnLp(ctx, 1.0f, 5));
        idRow.addView(btnRotateId, rowBtnLp(ctx, 0.95f, 5));
        c2.addView(idRow);
        page.addView(c2);

        // === CARD 3: SESSION, BREAK & BANKROLL GUARD ===
        LinearLayout c3 = cardBox(ctx, 8);
        c3.addView(sectionTitle(ctx, "SESSION, BREAK & BANKROLL"));

        LinearLayout sRow1 = row(ctx);
        ((LinearLayout.LayoutParams) sRow1.getLayoutParams()).topMargin = dp(ctx, 6);
        final TextView btnSessionCap = pillButton(ctx);
        final TextView btnBreakRange = pillButton(ctx);
        final TextView btnDailyCap = pillButton(ctx);
        sRow1.addView(btnSessionCap, rowBtnLp(ctx, 1f, 0));
        sRow1.addView(btnBreakRange, rowBtnLp(ctx, 1f, 5));
        sRow1.addView(btnDailyCap, rowBtnLp(ctx, 1f, 5));
        c3.addView(sRow1);

        LinearLayout sRow2 = row(ctx);
        ((LinearLayout.LayoutParams) sRow2.getLayoutParams()).topMargin = dp(ctx, 6);
        final TextView btnProfitCap = pillButton(ctx);
        final TextView btnStopLoss = pillButton(ctx);
        sRow2.addView(btnProfitCap, rowBtnLp(ctx, 1.15f, 0));
        sRow2.addView(btnStopLoss, rowBtnLp(ctx, 0.85f, 6));
        c3.addView(sRow2);
        page.addView(c3);

        // === CARD 4: ANTI-STREAK & CHEATER SHIELD ===
        LinearLayout c4 = cardBox(ctx, 8);
        c4.addView(sectionTitle(ctx, "ANTI-STREAK & CHEATER SHIELD"));

        LinearLayout aRow = row(ctx);
        ((LinearLayout.LayoutParams) aRow.getLayoutParams()).topMargin = dp(ctx, 6);
        final TextView btnAntiStreak = pillButton(ctx);
        final TextView btnTiltBreak = pillButton(ctx);
        final TextView btnCheaterHr = pillButton(ctx);
        aRow.addView(btnAntiStreak, rowBtnLp(ctx, 1.05f, 0));
        aRow.addView(btnTiltBreak, rowBtnLp(ctx, 0.95f, 5));
        aRow.addView(btnCheaterHr, rowBtnLp(ctx, 1.0f, 5));
        c4.addView(aRow);

        LinearLayout fRow = row(ctx);
        ((LinearLayout.LayoutParams) fRow.getLayoutParams()).topMargin = dp(ctx, 6);
        final TextView btnAnybrain = pillButton(ctx);
        final TextView btnP00Id = pillButton(ctx);
        final TextView btnAging = pillButton(ctx);
        fRow.addView(btnAnybrain, rowBtnLp(ctx, 1.05f, 0));
        fRow.addView(btnP00Id, rowBtnLp(ctx, 0.95f, 5));
        fRow.addView(btnAging, rowBtnLp(ctx, 1.0f, 5));
        c4.addView(fRow);
        page.addView(c4);

        // --- Click Listeners (all persist immediately via StealthConfig.save()) ---
        btnSafeTables.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                StealthConfig.reload(true);
                StealthConfig.forceSafeTables = !StealthConfig.forceSafeTables;
                StealthConfig.save();
                refreshAll.run();
            }
        });

        btnResetBreak.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                AqTuner.resetCooldownAndSession();
                refreshAll.run();
                toast(ctx, "Stealth break, streak & cap reset");
            }
        });

        btnSmartAi.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                StealthConfig.reload(true);
                StealthConfig.smartAutoQueueEnabled = !StealthConfig.smartAutoQueueEnabled;
                StealthConfig.save();
                refreshAll.run();
            }
        });

        btnBreakTrick.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                StealthConfig.reload(true);
                StealthConfig.smartBreakSteering = !StealthConfig.smartBreakSteering;
                StealthConfig.save();
                refreshAll.run();
            }
        });

        btnBurnMode.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                StealthConfig.reload(true);
                StealthConfig.smartBurnCheap = !StealthConfig.smartBurnCheap;
                StealthConfig.save();
                refreshAll.run();
            }
        });

        btnRiskCap.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                StealthConfig.reload(true);
                StealthConfig.smartRiskPct = nextInCycle(RISK_CAPS, StealthConfig.smartRiskPct);
                StealthConfig.save();
                refreshAll.run();
            }
        });

        btnResetBrain.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                SmartAutoQueueBrain.resetBrain();
                refreshAll.run();
                toast(ctx, "Smart AI table, UEBA & break model reset");
            }
        });

        btnWrGov.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                StealthConfig.reload(true);
                StealthConfig.winRateGovernor = !StealthConfig.winRateGovernor;
                StealthConfig.save();
                refreshAll.run();
            }
        });

        btnPoolGuard.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                StealthConfig.reload(true);
                StealthConfig.shadowPoolGuard = !StealthConfig.shadowPoolGuard;
                if (!StealthConfig.shadowPoolGuard && "SHADOW POOL".equals(StealthConfig.pauseReason)) {
                    StealthConfig.cooldownUntilMs = 0L;
                    StealthConfig.pauseReason = "";
                }
                StealthConfig.save();
                refreshAll.run();
            }
        });

        btnWarmup.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                StealthConfig.reload(true);
                StealthConfig.sessionWarmupEnabled = !StealthConfig.sessionWarmupEnabled;
                StealthConfig.save();
                refreshAll.run();
            }
        });

        btnHumanAp.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                StealthConfig.reload(true);
                StealthConfig.humanAutoPlayEnabled = !StealthConfig.humanAutoPlayEnabled;
                StealthConfig.save();
                refreshAll.run();
            }
        });

        btnNativeAp.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                StealthConfig.reload(true);
                StealthConfig.smartNativeAutoPlay = !StealthConfig.smartNativeAutoPlay;
                StealthConfig.save();
                refreshAll.run();
            }
        });

        btnOverlay3d.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                boolean nowOn = ShotOverlayController.setEnabled(!ShotOverlayController.isEnabled());
                refreshAll.run();
                toast(ctx, nowOn ? "3D Spin Overlay ON (takes effect next match)" : "3D Spin Overlay OFF");
            }
        });

        btnBindReal.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                String summary = callHumanizerBindReal(ctx);
                StealthConfig.reload(true);
                StealthConfig.dayStartCoins = 0L;
                StealthConfig.sessionPeakCoins = 0L;
                StealthConfig.sessionMatches = 0;
                StealthConfig.save();
                SmartAutoQueueBrain.resetBreakCycle();
                refreshAll.run();
                toast(ctx, "Bound slot to real device: " + summary);
            }
        });

        btnStableId.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                StealthConfig.reload(true);
                StealthConfig.stableDeviceId = !StealthConfig.stableDeviceId;
                StealthConfig.save();
                refreshAll.run();
            }
        });

        btnRotateId.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                String summary = callHumanizerRotate(ctx);
                StealthConfig.reload(true);
                StealthConfig.dayStartCoins = 0L;
                StealthConfig.sessionPeakCoins = 0L;
                StealthConfig.sessionMatches = 0;
                StealthConfig.accountActiveDays = 1;
                StealthConfig.save();
                SmartAutoQueueBrain.resetBreakCycle();
                refreshAll.run();
                toast(ctx, "Rotated " + summary);
            }
        });

        btnAnybrain.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                StealthConfig.reload(true);
                StealthConfig.anybrainShieldEnabled = !StealthConfig.anybrainShieldEnabled;
                StealthConfig.save();
                refreshAll.run();
            }
        });

        btnP00Id.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                StealthConfig.reload(true);
                StealthConfig.p00IdentitySpoofEnabled = !StealthConfig.p00IdentitySpoofEnabled;
                StealthConfig.save();
                refreshAll.run();
            }
        });

        btnAging.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                StealthConfig.reload(true);
                StealthConfig.accountAgingEnabled = !StealthConfig.accountAgingEnabled;
                StealthConfig.save();
                refreshAll.run();
            }
        });

        btnSessionCap.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                StealthConfig.reload(true);
                int next = nextInCycle(SESSION_CAPS, StealthConfig.sessionMaxMatches);
                StealthConfig.sessionMaxMatches = next;
                if (next > 0) {
                    if (StealthConfig.cooldownMinMinutes <= 0) {
                        StealthConfig.cooldownMinMinutes = 15;
                        StealthConfig.cooldownMaxMinutes = 30;
                    }
                    StealthConfig.sessionLimitEnabled = true;
                } else {
                    StealthConfig.sessionLimitEnabled = false;
                    clearSessionOnlyCooldown();
                }
                StealthConfig.save();
                refreshAll.run();
            }
        });

        btnBreakRange.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                StealthConfig.reload(true);
                boolean currentlyOn = StealthConfig.sessionLimitEnabled
                        && StealthConfig.sessionMaxMatches > 0
                        && StealthConfig.cooldownMinMinutes > 0;
                int curMin = currentlyOn ? StealthConfig.cooldownMinMinutes : 0;
                int idx = 1;
                for (int i = 0; i < BREAK_RANGES.length; i++) {
                    if (BREAK_RANGES[i][0] == curMin) {
                        idx = (i + 1) % BREAK_RANGES.length;
                        break;
                    }
                }
                StealthConfig.cooldownMinMinutes = BREAK_RANGES[idx][0];
                StealthConfig.cooldownMaxMinutes = BREAK_RANGES[idx][1];
                if (StealthConfig.cooldownMinMinutes > 0) {
                    if (StealthConfig.sessionMaxMatches <= 0) StealthConfig.sessionMaxMatches = 9;
                    StealthConfig.sessionLimitEnabled = true;
                } else {
                    StealthConfig.sessionLimitEnabled = false;
                    clearSessionOnlyCooldown();
                }
                StealthConfig.save();
                refreshAll.run();
            }
        });

        btnDailyCap.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                StealthConfig.reload(true);
                StealthConfig.dailyMatchCap = nextInCycle(DAILY_CAPS, StealthConfig.dailyMatchCap);
                if (StealthConfig.dailyMatchCap == 0 && "DAILY CAP".equals(StealthConfig.pauseReason)) {
                    StealthConfig.cooldownUntilMs = 0L;
                    StealthConfig.pauseReason = "";
                }
                StealthConfig.save();
                refreshAll.run();
            }
        });

        btnProfitCap.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                StealthConfig.reload(true);
                StealthConfig.dailyProfitCapCoins = nextLongInCycle(PROFIT_CAPS, StealthConfig.dailyProfitCapCoins);
                if (StealthConfig.dailyProfitCapCoins == 0L && "PROFIT CAP".equals(StealthConfig.pauseReason)) {
                    StealthConfig.cooldownUntilMs = 0L;
                    StealthConfig.pauseReason = "";
                }
                StealthConfig.save();
                refreshAll.run();
            }
        });

        btnStopLoss.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                StealthConfig.reload(true);
                StealthConfig.stopLossPct = nextInCycle(STOP_LOSS_PCTS, StealthConfig.stopLossPct);
                if (StealthConfig.stopLossPct == 0 && "STOP-LOSS".equals(StealthConfig.pauseReason)) {
                    StealthConfig.cooldownUntilMs = 0L;
                    StealthConfig.pauseReason = "";
                }
                StealthConfig.save();
                refreshAll.run();
            }
        });

        btnAntiStreak.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                StealthConfig.reload(true);
                StealthConfig.antiStreakMax = nextInCycle(ANTI_STREAK_CAPS, StealthConfig.antiStreakMax);
                if (StealthConfig.antiStreakMax == 0 && "STREAK COOL".equals(StealthConfig.pauseReason)) {
                    StealthConfig.cooldownUntilMs = 0L;
                    StealthConfig.pauseReason = "";
                }
                StealthConfig.save();
                refreshAll.run();
            }
        });

        btnTiltBreak.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                StealthConfig.reload(true);
                StealthConfig.tiltWalkAwayEnabled = !StealthConfig.tiltWalkAwayEnabled;
                if (!StealthConfig.tiltWalkAwayEnabled && "TILT BREAK".equals(StealthConfig.pauseReason)) {
                    StealthConfig.cooldownUntilMs = 0L;
                    StealthConfig.pauseReason = "";
                }
                StealthConfig.save();
                refreshAll.run();
            }
        });

        btnCheaterHr.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                StealthConfig.reload(true);
                StealthConfig.cheaterHourShield = !StealthConfig.cheaterHourShield;
                StealthConfig.save();
                refreshAll.run();
            }
        });

        // --- Live UI Refresher ---
        refreshers.add(new Runnable() {
            public void run() {
                long now = System.currentTimeMillis();
                StealthConfig.reloadIfDiskChanged(now);
                SmartAutoQueueBrain.reloadIfDiskChanged(now);
                String status = AqTuner.getStatusTextAt(now);
                badge.setText(status);
                boolean warn = !"READY".equals(status);
                Boolean prevWarn = (badge.getTag() instanceof Boolean) ? (Boolean) badge.getTag() : null;
                if (prevWarn == null || prevWarn.booleanValue() != warn) {
                    badge.setTag(Boolean.valueOf(warn));
                    badge.setBackground(roundBox(ctx,
                            warn ? COL_AMBER_BG : COL_GREEN_BG,
                            warn ? COL_AMBER_BD : COL_GREEN_BD, 6, 1));
                    badge.setTextColor(warn ? COL_AMBER_TXT : COL_GREEN_TXT);
                }

                int wr = AqTuner.getWinRatePct();
                String wrStr = wr >= 0
                        ? (wr + "% (" + StealthConfig.totalWins + "W/" + StealthConfig.totalLosses + "L)")
                        : "--";
                String stk = StealthConfig.curWinStreak > 0
                        ? ("W" + StealthConfig.curWinStreak)
                        : (StealthConfig.curLossStreak > 0 ? ("L" + StealthConfig.curLossStreak) : "0");
                int quar = AqTuner.getQuarantinedTierCount();
                tvStat1.setText("Win: " + wrStr + "  |  Streak: " + stk + "  |  Quar: " + quar);

                boolean breakActive = StealthConfig.sessionLimitEnabled
                        && StealthConfig.sessionMaxMatches > 0
                        && StealthConfig.cooldownMinMinutes > 0;
                String sessStr = breakActive
                        ? (StealthConfig.sessionMatches + "/" + StealthConfig.sessionMaxMatches)
                        : (StealthConfig.sessionMatches + "/OFF");
                int effDayCap = StealthConfig.effectiveDailyCap();
                String dayStr = effDayCap > 0
                        ? (StealthConfig.dailyMatches + "/" + effDayCap)
                        : (StealthConfig.dailyMatches + "/OFF");
                String profStr = formatSignedCoins(AqTuner.getDailyProfitCoins());
                tvStat2.setText("Sess: " + sessStr + "  |  Daily: " + dayStr + "  |  Today: " + profStr);

                btnSafeTables.setText("Cap <=20K: " + (StealthConfig.forceSafeTables ? "ON" : "OFF"));
                stylePill(ctx, btnSafeTables, StealthConfig.forceSafeTables);

                tvSmartHud.setText(AqTuner.getSmartHudLine());
                tvUebaHud.setText(AqTuner.getUebaHudLine());
                tvHumanHud.setText(AqTuner.getHumanApHudLine());
                btnSmartAi.setText("Smart AI: " + (StealthConfig.smartAutoQueueEnabled ? "ON" : "OFF"));
                stylePill(ctx, btnSmartAi, StealthConfig.smartAutoQueueEnabled);

                btnBreakTrick.setText("BrkTrick: " + (StealthConfig.smartBreakSteering ? "ON" : "OFF"));
                stylePill(ctx, btnBreakTrick, StealthConfig.smartBreakSteering);

                btnBurnMode.setText(StealthConfig.smartBurnCheap ? "Burn: 100-5K" : "Burn: Mask");
                stylePill(ctx, btnBurnMode, StealthConfig.smartBurnCheap);

                btnWrGov.setText("WR Gov: " + (StealthConfig.winRateGovernor ? "ON" : "OFF"));
                stylePill(ctx, btnWrGov, StealthConfig.winRateGovernor);

                btnPoolGuard.setText("PoolGrd: " + (StealthConfig.shadowPoolGuard ? "ON" : "OFF"));
                stylePill(ctx, btnPoolGuard, StealthConfig.shadowPoolGuard);

                btnWarmup.setText("Warmup: " + (StealthConfig.sessionWarmupEnabled ? "ON" : "OFF"));
                stylePill(ctx, btnWarmup, StealthConfig.sessionWarmupEnabled);

                btnHumanAp.setText("Human AP: " + (StealthConfig.humanAutoPlayEnabled ? "ON" : "OFF"));
                stylePill(ctx, btnHumanAp, StealthConfig.humanAutoPlayEnabled);

                btnNativeAp.setText("AutoSpin: " + (StealthConfig.smartNativeAutoPlay ? "AUTO" : "LOCK"));
                stylePill(ctx, btnNativeAp, StealthConfig.smartNativeAutoPlay);

                boolean ovOn = ShotOverlayController.isEnabled();
                btnOverlay3d.setText("3D Overlay: " + (ovOn ? "ON" : "OFF"));
                stylePill(ctx, btnOverlay3d, ovOn);

                int rCap = StealthConfig.smartRiskPct;
                String riskLabel = (rCap > 0) ? ("Risk Cap: " + rCap + "%")
                        : (rCap < 0 ? ("Risk Cap: Flat " + (-rCap) + "%") : "Risk Cap: OFF");
                btnRiskCap.setText(riskLabel);
                stylePill(ctx, btnRiskCap, StealthConfig.smartAutoQueueEnabled && rCap != 0);

                String fortAb = StealthConfig.fortressAnybrainStatus;
                String fortId = StealthConfig.fortressIdentityStatus;
                String fortOv = StealthConfig.fortressOverlayStatus;
                String fortSuffix = (fortAb != null && fortAb.length() > 0)
                        ? ("  |  AB:" + fortAb
                                + "  OV:" + (fortOv != null && fortOv.length() > 0 ? fortOv : "--")
                                + "  ID:" + (fortId != null && fortId.length() > 0 ? fortId : "--"))
                        : "";
                tvIdentity.setText(callHumanizerSummary(ctx) + fortSuffix);
                int activeSlot = callHumanizerActiveSlot(ctx);
                for (int s = 0; s < 3; s++) {
                    stylePill(ctx, btnSlots[s], StealthConfig.stableDeviceId && (activeSlot == s + 1));
                }

                btnStableId.setText("Stable ID: " + (StealthConfig.stableDeviceId ? "ON" : "OFF"));
                stylePill(ctx, btnStableId, StealthConfig.stableDeviceId);

                btnSessionCap.setText(StealthConfig.sessionMaxMatches > 0
                        ? ("Sess: " + StealthConfig.sessionMaxMatches + " gms")
                        : "Sess: OFF");
                stylePill(ctx, btnSessionCap, breakActive);

                btnBreakRange.setText(breakActive
                        ? ("Break: " + StealthConfig.cooldownMinMinutes + "-" + StealthConfig.cooldownMaxMinutes + "m")
                        : "Break: OFF");
                stylePill(ctx, btnBreakRange, breakActive);

                btnDailyCap.setText(effDayCap > 0
                        ? ("Daily: " + effDayCap)
                        : "Daily: OFF");
                stylePill(ctx, btnDailyCap, effDayCap > 0);

                btnAnybrain.setText("Anybrain: " + (StealthConfig.anybrainShieldEnabled ? "MUTE" : "OFF"));
                stylePill(ctx, btnAnybrain, StealthConfig.anybrainShieldEnabled);

                btnP00Id.setText("P00 ID: " + (StealthConfig.p00IdentitySpoofEnabled ? "SPOOF" : "REAL"));
                stylePill(ctx, btnP00Id, StealthConfig.p00IdentitySpoofEnabled);

                btnAging.setText(StealthConfig.accountAgingEnabled
                        ? ("Aging: D" + StealthConfig.accountActiveDays)
                        : "Aging: OFF");
                stylePill(ctx, btnAging, StealthConfig.accountAgingEnabled);

                btnProfitCap.setText(StealthConfig.dailyProfitCapCoins > 0L
                        ? ("Profit Cap: " + formatCoins(StealthConfig.dailyProfitCapCoins))
                        : "Profit Cap: OFF");
                stylePill(ctx, btnProfitCap, StealthConfig.dailyProfitCapCoins > 0L);

                btnStopLoss.setText(StealthConfig.stopLossPct > 0
                        ? ("Stop-Loss: " + StealthConfig.stopLossPct + "%")
                        : "Stop-Loss: OFF");
                stylePill(ctx, btnStopLoss, StealthConfig.stopLossPct > 0);

                btnAntiStreak.setText(StealthConfig.antiStreakMax > 0
                        ? ("Anti-Stk: " + StealthConfig.antiStreakMax + "W")
                        : "Anti-Stk: OFF");
                stylePill(ctx, btnAntiStreak, StealthConfig.antiStreakMax > 0);

                btnTiltBreak.setText("Tilt: " + (StealthConfig.tiltWalkAwayEnabled ? "ON" : "OFF"));
                stylePill(ctx, btnTiltBreak, StealthConfig.tiltWalkAwayEnabled);

                btnCheaterHr.setText("CheatHr: " + (StealthConfig.cheaterHourShield ? "ON" : "OFF"));
                stylePill(ctx, btnCheaterHr, StealthConfig.cheaterHourShield);
            }
        });

        return page;
    }

    private static void clearSessionOnlyCooldown() {
        long now = System.currentTimeMillis();
        if (!StealthConfig.isDailyCapReached(now) && !StealthConfig.isDailyProfitCapReached(now)) {
            StealthConfig.cooldownUntilMs = 0L;
            StealthConfig.pauseReason = "";
        }
    }

    private static String formatCoins(long c) {
        long a = Math.abs(c);
        if (a >= 1_000_000L) {
            return (a % 1_000_000L == 0L) ? ((a / 1_000_000L) + "M") : String.format("%.1fM", a / 1_000_000.0);
        }
        if (a >= 1_000L) {
            return (a % 1_000L == 0L) ? ((a / 1_000L) + "K") : String.format("%.1fK", a / 1_000.0);
        }
        return String.valueOf(a);
    }

    private static String formatSignedCoins(long delta) {
        if (delta == 0L) return "0";
        return (delta > 0L ? "+" : "-") + formatCoins(delta);
    }

    private static void ensureHumanizerMethods() {
        if (humResolved) return;
        humResolved = true;
        try {
            Class<?> c = Class.forName("com.akfree.Humanizer");
            mHumSummary = c.getMethod("getCurrentSummary", Context.class);
            mHumActiveSlot = c.getMethod("getActiveSlot", Context.class);
            mHumSwitchSlot = c.getMethod("switchSlot", Context.class, int.class);
            mHumRotate = c.getMethod("rotateIdentity", Context.class);
            mHumBindReal = c.getMethod("bindRealDevice", Context.class);
        } catch (Throwable ignored) {}
    }

    private static String callHumanizerBindReal(Context ctx) {
        try {
            ensureHumanizerMethods();
            if (mHumBindReal != null) {
                Object res = mHumBindReal.invoke(null, ctx);
                if (res instanceof String) return (String) res;
            }
        } catch (Throwable ignored) {}
        return "REAL";
    }

    private static String callHumanizerSummary(Context ctx) {
        try {
            ensureHumanizerMethods();
            if (mHumSummary != null) {
                Object res = mHumSummary.invoke(null, ctx);
                if (res instanceof String) return (String) res;
            }
        } catch (Throwable ignored) {}
        return "[A1] stable";
    }

    private static int callHumanizerActiveSlot(Context ctx) {
        try {
            ensureHumanizerMethods();
            if (mHumActiveSlot != null) {
                Object res = mHumActiveSlot.invoke(null, ctx);
                if (res instanceof Integer) return ((Integer) res).intValue();
            }
        } catch (Throwable ignored) {}
        return 1;
    }

    private static String callHumanizerSwitchSlot(Context ctx, int slot) {
        try {
            ensureHumanizerMethods();
            if (mHumSwitchSlot != null) {
                Object res = mHumSwitchSlot.invoke(null, ctx, Integer.valueOf(slot));
                if (res instanceof String) return (String) res;
            }
        } catch (Throwable ignored) {}
        return "[A" + slot + "]";
    }

    private static String callHumanizerRotate(Context ctx) {
        try {
            ensureHumanizerMethods();
            if (mHumRotate != null) {
                Object res = mHumRotate.invoke(null, ctx);
                if (res instanceof String) return (String) res;
            }
        } catch (Throwable ignored) {}
        return "rotated";
    }

    private static int nextInCycle(int[] arr, int cur) {
        for (int i = 0; i < arr.length; i++) {
            if (arr[i] == cur) return arr[(i + 1) % arr.length];
        }
        return arr[0];
    }

    private static long nextLongInCycle(long[] arr, long cur) {
        for (int i = 0; i < arr.length; i++) {
            if (arr[i] == cur) return arr[(i + 1) % arr.length];
        }
        return arr[0];
    }

    private static LinearLayout cardBox(Context ctx, int topMarginDp) {
        LinearLayout card = new LinearLayout(ctx);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setBackground(roundBox(ctx, COL_CARD_BG, COL_CARD_BORDER, 9, 1));
        int p = dp(ctx, 9);
        card.setPadding(p, dp(ctx, 8), p, dp(ctx, 8));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.topMargin = dp(ctx, topMarginDp);
        card.setLayoutParams(lp);
        return card;
    }

    private static TextView sectionTitle(Context ctx, String txt) {
        TextView tv = new TextView(ctx);
        tv.setText(txt);
        tv.setTextColor(COL_GOLD);
        tv.setTextSize(10.5f);
        tv.setTypeface(Typeface.DEFAULT_BOLD);
        tv.setSingleLine(true);
        tv.setEllipsize(TextUtils.TruncateAt.END);
        return tv;
    }

    private static TextView mutedLine(Context ctx, int topDp) {
        TextView tv = new TextView(ctx);
        tv.setTextColor(COL_TEXT_MUTED);
        tv.setTextSize(9.8f);
        tv.setSingleLine(true);
        tv.setEllipsize(TextUtils.TruncateAt.END);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.topMargin = dp(ctx, topDp);
        tv.setLayoutParams(lp);
        return tv;
    }

    private static LinearLayout row(Context ctx) {
        LinearLayout ll = new LinearLayout(ctx);
        ll.setOrientation(LinearLayout.HORIZONTAL);
        ll.setGravity(Gravity.CENTER_VERTICAL);
        ll.setLayoutParams(new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        return ll;
    }

    private static TextView pillButton(Context ctx) {
        TextView tv = pillText(ctx, "", 10f);
        tv.setClickable(true);
        tv.setFocusable(true);
        return tv;
    }

    private static TextView pillText(Context ctx, String text, float sp) {
        TextView tv = new TextView(ctx);
        tv.setText(text);
        tv.setTextSize(sp);
        tv.setTextColor(COL_TEXT_PRI);
        tv.setGravity(Gravity.CENTER);
        tv.setSingleLine(true);
        tv.setEllipsize(TextUtils.TruncateAt.END);
        tv.setPadding(dp(ctx, 6), dp(ctx, 5), dp(ctx, 6), dp(ctx, 5));
        return tv;
    }

    private static void stylePill(Context ctx, TextView tv, boolean active) {
        Object tag = tv.getTag();
        if (tag instanceof Boolean && ((Boolean) tag).booleanValue() == active) {
            return;
        }
        tv.setTag(Boolean.valueOf(active));
        tv.setBackground(roundBox(ctx,
                active ? COL_PILL_ON_BG : COL_PILL_OFF_BG,
                active ? COL_PILL_ON_BD : COL_PILL_OFF_BD, 7, 1));
        tv.setTextColor(active ? COL_GOLD : COL_TEXT_PRI);
    }

    private static LinearLayout.LayoutParams rowBtnLp(Context ctx, float weight, int leftDp) {
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, weight);
        lp.leftMargin = dp(ctx, leftDp);
        return lp;
    }

    private static GradientDrawable roundBox(Context ctx, int fill, int stroke, int radiusDp, int strokeDp) {
        GradientDrawable gd = new GradientDrawable();
        gd.setShape(GradientDrawable.RECTANGLE);
        gd.setColor(fill);
        gd.setCornerRadius(dp(ctx, radiusDp));
        if (strokeDp > 0) {
            gd.setStroke(Math.max(1, dp(ctx, strokeDp)), stroke);
        }
        return gd;
    }

    private static int dp(Context ctx, int v) {
        float d = 2.5f;
        try { d = ctx.getResources().getDisplayMetrics().density; } catch (Throwable ignored) {}
        return Math.round(v * d);
    }

    private static void toast(Context ctx, String msg) {
        try {
            if (ctx == null) return;
            Context app = ctx.getApplicationContext();
            Toast.makeText(app != null ? app : ctx, msg, Toast.LENGTH_SHORT).show();
        } catch (Throwable ignored) {}
    }
}
