unit ZSuite.UI.Helper;

{$mode objfpc}{$H+}
{$CODEPAGE UTF8}

interface

uses
  Classes, SysUtils, Controls, StdCtrls, ExtCtrls, ZSuite.UI.Tokens;

{ 在系统默认浏览器打开 URL；失败返回 False（调用方给可复制 URL） }
function ZOpenURL(const Url: string): Boolean;

{ 按 token 主题设置面板底色，关闭父背景 }
procedure ZPaintPanel(P: TPanel; const T: TThemeTokens; AIsHeader: Boolean = False);

{ 统一按钮配色：Primary / Secondary / Ghost / Danger / Subtle }
type
  TZButtonKind = (zbPrimary, zbSecondary, zbGhost, zbDanger, zbSubtle);

procedure ZPaintButton(B: TButton; const T: TThemeTokens; Kind: TZButtonKind;
  Enabled: Boolean = True);

{ v1.1 扁平按钮六态着色：Enabled / Selected / Busy }
procedure ZPaintFlat(B: TButton; const T: TThemeTokens; Kind: TZButtonKind;
  Enabled: Boolean = True; Selected: Boolean = False; Busy: Boolean = False);

implementation

{$IFDEF WINDOWS}
uses Windows, ShellAPI;
{$ENDIF}

function ZOpenURL(const Url: string): Boolean;
{$IFDEF WINDOWS}
var
  R: HINST;
begin
  Result := False;
  if Url = '' then Exit;
  R := ShellExecute(0, 'open', PChar(Url), nil, nil, SW_SHOWNORMAL);
  Result := R > 32;
end;
{$ELSE}
begin
  Result := False;
end;
{$ENDIF}

procedure ZPaintPanel(P: TPanel; const T: TThemeTokens; AIsHeader: Boolean);
begin
  if P = nil then Exit;
  P.ParentBackground := False;
  if AIsHeader then
    P.Color := T.HeaderBgColor
  else
    P.Color := T.SurfaceColor;
end;

procedure ZPaintButton(B: TButton; const T: TThemeTokens; Kind: TZButtonKind;
  Enabled: Boolean);
begin
  if B = nil then Exit;
  B.Font.Name := TK_FONT_FAMILY;
  B.Font.Height := TK_HEIGHT_BODY;
  B.ParentFont := False;
  if not Enabled then
  begin
    B.Color := T.Surface2Color;
    B.Font.Color := T.MutedColor;
    Exit;
  end;
  case Kind of
    zbPrimary:
      begin
        B.Color := T.AccentFillColor;
        B.Font.Color := T.OnAccentColor;
      end;
    zbSecondary:
      begin
        B.Color := T.Surface2Color;
        B.Font.Color := T.TextColor;
      end;
    zbGhost:
      begin
        B.Color := T.HeaderBgColor;
        B.Font.Color := T.HeaderTextColor;
      end;
    zbDanger:
      begin
        B.Color := T.DangerColor;
        B.Font.Color := T.OnAccentColor;
      end;
    zbSubtle:
      begin
        B.Color := T.Surface2Color;
        B.Font.Color := T.Text2Color;
      end;
  end;
end;

procedure ZPaintFlat(B: TButton; const T: TThemeTokens; Kind: TZButtonKind;
  Enabled: Boolean; Selected: Boolean; Busy: Boolean);
begin
  if B = nil then Exit;
  B.Font.Name := TK_FONT_FAMILY;
  B.Font.Height := TK_HEIGHT_BODY;
  B.ParentFont := False;
  if (not Enabled) or Busy then
  begin
    B.Color := T.Surface2Color;
    B.Font.Color := T.MutedColor;
    Exit;
  end;
  if Selected then
  begin
    B.Color := T.SelectedColor;
    B.Font.Color := T.TextColor;
    Exit;
  end;
  case Kind of
    zbPrimary:
      begin B.Color := T.AccentFillColor; B.Font.Color := T.OnAccentColor; end;
    zbSecondary:
      begin B.Color := T.Surface2Color; B.Font.Color := T.TextColor; end;
    zbGhost:
      begin B.Color := T.SurfaceColor; B.Font.Color := T.Text2Color; end;
    zbDanger:
      begin B.Color := T.DangerColor; B.Font.Color := T.OnAccentColor; end;
    zbSubtle:
      begin B.Color := T.Surface2Color; B.Font.Color := T.Text2Color; end;
  end;
end;

end.
