# Paseo plugin UI

## Surfaces and type

Use `theme.colors` from the host contribution. Use `surface0` for the screen and cards, `surface1` for panes and grouped regions, and `surface2` for small insets and pressed or selected states. Nest `surface0` cards inside a `surface1` pane, with `border` and a consistent radius to preserve the hierarchy when the colors are close.

Use `foreground` for headings, body copy, and control labels, and `foregroundMuted` for field labels and metadata. Give the current item title the strongest weight. Use a consistent spacing rhythm for fields, sections, and panes. For example, Workboard uses 22–24 px for its detail title, 14 px for body copy, 12 px for metadata, and 12–16 px for card padding. Follow the surrounding host UI when choosing values.

Accompany status colors with visible text. Use the same labels and presentation across list and detail. Choose `accent`, `statusSuccess`, `statusWarning`, or `statusDanger` when the meaning matches. Expose selected, checked, expanded, and disabled states through accessibility props.

## Actions and feedback

Use `accent` and `accentForeground` for the primary action of a group, a quiet surface and border for secondary actions, and `statusDanger` with explicit labels for destructive actions. Keep confirmation and cancellation available where the action requires them. Preserve visible keyboard focus and communicate disabled or pending states.

Keep pending, success, and error messages visible even when saving near the bottom of a long form. Differentiate these states with text and announce changes through the host's accessible feedback. A failed save should retain the draft and explain the recovery action. Try ordinary action failures such as unavailable navigation as well as stale or invalid form saves.

## Wide and compact layouts

Use React Native primitives and `layout.compact`, plus measured plugin content width when a sidebar or panel can reduce the available space. Lay out context and content side by side when both fit. On compact screens, use one vertical flow and disclosures for optional context.

Keep back navigation and feedback reachable while content scrolls. Constrain text and links to their region, allow flex children to shrink, and wrap action rows. For truncated context labels, expose the full accessibility label and show the full title in detail. Check long titles, multiline text, and unbroken URLs. Verify focus and scroll position when returning.

## Verify with the host

- Compare the same fixture and view in light and dark at wide and compact widths. At the wide size, check the content with the sidebar open.
- Use Tab and Shift+Tab to inspect focus order and visibility, then Enter or Space to operate controls. Inspect disclosure, selection, and feedback. Use the official web client and check the installed native screen when available.
- Exercise navigation, a successful save, and a rejected save with disposable data. Check what was persisted and what stayed in the draft. Use read-only navigation to inspect a live installation.
- Record the host version with `paseo --version` and the source and running state with `paseo plugin ls <id>`. Compare installed UI files to source, run the plugin type check, and record the platforms, behaviors, and errors actually verified.

## Open the Workboard reference

In Paseo, select the host with the `workboard` plugin, open **작업 보드** in the sidebar, and select a card. Inspect the context pane and detail cards in a wide window, then narrow the window and inspect their order and back navigation. Check both palettes through Settings → Appearance or the system theme.

The local install is `~/.local/share/workboard/paseo`. The Workboard source is `paseo/client/board.tsx` in the repository, which on this machine is `~/Documents/repositories/work-board`. Use the active task worktree to inspect a change that is still local. From the Workboard worktree, `./install.sh --paseo` installs and reloads the plugin. `./install.sh --paseo --verify-only` verifies its path and running state. Verify the screen and its behavior in the host as well.
