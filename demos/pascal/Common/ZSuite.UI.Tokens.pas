{ ZSuite.UI.Tokens.pas -- 由 generator/gen_tokens_pas.py 从 ui-tokens.v1.json 生成; 勿手改 }
unit ZSuite.UI.Tokens;

{$mode objfpc}{$H+}
{$CODEPAGE UTF8}

interface

uses
  Classes, SysUtils, Graphics;

const
  TK_THEME_LIGHT = 'light';
  TK_THEME_DARK  = 'dark';
  TK_KIT_VERSION = '1.1.0';
  TK_TOKEN_SCHEMA = 'zsuite.ui-tokens';
  TK_DEFAULT_THEME = 'light';

  TK_FONT_FAMILY = 'Microsoft YaHei UI';
  TK_FONT_FAMILY_FALLBACK = 'Segoe UI';
  TK_FONT_MONO = 'Cascadia Mono';

  TK_HEIGHT_BODY = -13;
  TK_HEIGHT_META = -12;
  TK_HEIGHT_SECTION = -14;
  TK_HEIGHT_VIEWER_TITLE = -17;
  TK_HEIGHT_DIALOG_TITLE = -19;
  TK_HEIGHT_BRAND = -23;
  TK_HEIGHT_DIALOG_BODY = -16;

  TK_GRID = 4;
  TK_RADIUS_BUTTON = 10;
  TK_RADIUS_INPUT = 10;
  TK_RADIUS_CARD = 10;
  TK_RADIUS_FLOATING = 12;
  TK_RADIUS_MAX = 16;
  TK_HEADER_HEIGHT = 64;
  TK_STATUSBAR_HEIGHT = 28;
  TK_SIDEBAR_WIDTH = 260;
  TK_INSPECTOR_WIDTH = 360;
  TK_ACTIONBAR_HEIGHT = 66;
  TK_DIALOG_HEADER_HEIGHT = 84;
  TK_HIT_TARGET_MIN = 24;
  TK_NAV_RAIL_WIDTH = 76;
  TK_ROW_RICH = 62;
  TK_ROW_TABLE = 30;
  TK_ICON_TILE = 34;
  TK_TOOLBAR_CONTROL = 28;
  TK_SESSION_DOCK_WIDTH = 360;

type
  TThemeTokens = record
    BgColor: TColor;
    SurfaceColor: TColor;
    Surface2Color: TColor;
    Surface3Color: TColor;
    BorderColor: TColor;
    BorderControlColor: TColor;
    TextColor: TColor;
    Text2Color: TColor;
    MutedColor: TColor;
    AccentColor: TColor;
    AccentFillColor: TColor;
    AccentHoverColor: TColor;
    OnAccentColor: TColor;
    SelectedColor: TColor;
    HeaderBgColor: TColor;
    HeaderTextColor: TColor;
    SuccessColor: TColor;
    WarningColor: TColor;
    DangerColor: TColor;
    FocusRingColor: TColor;
  end;

const
  TK_LIGHT: TThemeTokens = (
    BgColor: $FAF6F5; SurfaceColor: $FFFFFF; Surface2Color: $F7F2EE; Surface3Color: $F0E8E2; BorderColor: $EAE1DD; BorderControlColor: $A38C7C; TextColor: $37291F; Text2Color: $63554B; MutedColor: $80726B; AccentColor: $EB6325; AccentFillColor: $EB6325; AccentHoverColor: $D84E1D; OnAccentColor: $FFFFFF; SelectedColor: $FFF2EA; HeaderBgColor: $37291F; HeaderTextColor: $FBFAF9; SuccessColor: $7A9D0F; WarningColor: $1F79B7; DangerColor: $4C4CDC; FocusRingColor: $EB6325);

  TK_DARK: TThemeTokens = (
    BgColor: $1F1A19; SurfaceColor: $2C2523; Surface2Color: $372E2B; Surface3Color: $423834; BorderColor: $4A3E3A; BorderControlColor: $A38C7C; TextColor: $F8F4F2; Text2Color: $DED0C7; MutedColor: $B2A19A; AccentColor: $FAA560; AccentFillColor: $EB6325; AccentHoverColor: $F6823B; OnAccentColor: $FFFFFF; SelectedColor: $5A3B24; HeaderBgColor: $271811; HeaderTextColor: $F6F4F3; SuccessColor: $99D334; WarningColor: $24BFFB; DangerColor: $7171F8; FocusRingColor: $FAA560);

function TKTheme(ADark: Boolean): TThemeTokens;
function TKIsSupported(const ATheme: string): Boolean;

implementation

function TKTheme(ADark: Boolean): TThemeTokens;
begin
  if ADark then Result := TK_DARK else Result := TK_LIGHT;
end;

function TKIsSupported(const ATheme: string): Boolean;
begin
  Result := (ATheme = TK_THEME_LIGHT) or (ATheme = TK_THEME_DARK);
end;

end.
