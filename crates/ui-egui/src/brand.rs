//! Norite suite and WulfeniteCAD marks. The SVGs are the approved Norite brand kit, embedded
//! unchanged. The interface theme that uses them is [`crate::theme`] ("Norite WulfeniteCAD").

/// The name of the interface theme.
pub const THEME_NAME: &str = "Norite WulfeniteCAD";

/// WulfeniteCAD app icon (flat badge `#BD550F`, Bone `#F2EEE6` glyph).
pub const ICON_SVG: &[u8] = include_bytes!("../../../assets/app-icon/wulfenitecad.svg");
/// Norite horizontal lockup for light grounds (Ink on Bone).
pub const NORITE_LOCKUP_LIGHT: &[u8] = include_bytes!("../../../docs/brand/norite-lockup-light.svg");
/// Norite horizontal lockup for dark grounds (Bone on Ink).
pub const NORITE_LOCKUP_DARK: &[u8] = include_bytes!("../../../docs/brand/norite-lockup-dark.svg");

/// Wulfenite badge `#BD550F`.
pub const BADGE_RGB: [u8; 3] = [0xBD, 0x55, 0x0F];
/// Wulfenite tint on dark `#F58E30`.
pub const TINT_RGB: [u8; 3] = [0xF5, 0x8E, 0x30];

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn embedded_marks_are_the_norite_wulfenite_svgs() {
        let icon = std::str::from_utf8(ICON_SVG).unwrap();
        assert!(icon.contains("#BD550F") && icon.contains("#F2EEE6"), "{THEME_NAME}");
        assert!(std::str::from_utf8(NORITE_LOCKUP_LIGHT).unwrap().contains("svg"));
        assert!(std::str::from_utf8(NORITE_LOCKUP_DARK).unwrap().contains("svg"));
        assert_eq!(THEME_NAME, "Norite WulfeniteCAD");
    }
}
