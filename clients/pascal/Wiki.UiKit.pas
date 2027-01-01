unit Wiki.UiKit;
{ ============================================================================
  Wiki.UiKit - shared desktop visual tokens, language persistence and button
  helpers for zWiki Studio / Submitter / Review (LCL).

  The palette and paint helpers come straight from the ZSuite token unit used
  by Z-AgentHub / Z-AgentChat (ZSuite.UI.Tokens + ZSuite.UI.Helper), so the
  Wiki desktop tools share the exact same visual language instead of defining
  their own colours.

  All layout stays in each form's .lfm; this unit only supplies colours,
  bilingual lookup and persisted ui language (%LOCALAPPDATA%\zWiki-LF\desktop_ui.ini).
  ============================================================================ }
{$mode delphi}{$H+}
{$CODEPAGE UTF8}

interface

uses
  SysUtils, Classes, Controls, Forms, StdCtrls, Buttons, Graphics, IniFiles, Windows,
  ZSuite.UI.Tokens, ZSuite.UI.Helper;

function UiLoc(const Lang, Zh, En: string): string;
function UiLoadLang(const FormKey: string; out Lang: string): Boolean;
procedure UiSaveLang(const FormKey, Lang: string; out Saved: Boolean);
procedure UiStylePrimary(Btn: TButton);
procedure UiStyleSecondary(Btn: TButton);
procedure UiStyleDanger(Btn: TButton);
procedure UiStyleLang(Btn: TButton; Active: Boolean);
function UiTokens: TThemeTokens;

const
  { TColor is $00BBGGRR; these equal the ZSuite TK_LIGHT tokens. }
  UI_COLOR_BG = $00F5F6FA;       { BgColor       #FAF6F5 }
  UI_COLOR_CARD = $00FFFFFF;     { SurfaceColor  #FFFFFF }
  UI_COLOR_CARD2 = $00EEF2F7;    { Surface2Color #F7F2EE }
  UI_COLOR_BORDER = $00DDE1EA;   { BorderColor   #EAE1DD }
  UI_COLOR_TEXT = $001F2937;     { TextColor     #37291F }
  UI_COLOR_TEXT2 = $004B5563;    { Text2Color    #63554B }
  UI_COLOR_MUTED = $006B7280;    { MutedColor    #80726B }
  UI_COLOR_ACCENT = $002563EB;   { AccentColor   #EB6325 }
  UI_COLOR_ACCENT_HOVER = $001D4ED8; { AccentHoverColor #D84E1D }
  UI_COLOR_HEADER = $001F2937;   { HeaderBgColor #37291F }
  UI_COLOR_HEADER_TEXT = $00F9FAFB; { HeaderTextColor #FBFAF9 }
  UI_COLOR_HEADER_SUB = $00C7D0DE;  { light text on dark header (#DED0C7) }
  UI_COLOR_OK = $000F9D7A;       { SuccessColor  #7A9D0F }
  UI_COLOR_DANGER = $00DC4C4C;   { DangerColor   #4C4CDC }
  UI_COLOR_SELECTED = $00EAF2FF; { SelectedColor #FFF2EA }

implementation

function UiTokens: TThemeTokens;
begin
  Result := TKTheme(False);
end;

function UiIniPath: string;
var
  base: string;
  buf: array[0..1023] of Char;
  n: DWORD;
begin
  n := GetEnvironmentVariable(PChar('LOCALAPPDATA'), @buf[0], Length(buf));
  if n > 0 then
    base := string(buf)
  else
    base := ExtractFileDir(ParamStr(0));
  Result := IncludeTrailingPathDelimiter(base) + 'zWiki-LF';
  if not DirectoryExists(Result) then
    try
      ForceDirectories(Result);
    except
    end;
  Result := IncludeTrailingPathDelimiter(Result) + 'desktop_ui.ini';
end;

function UiSystemDefaultLang: string;
begin
  if (SysLocale.DefaultLCID and $3FF) = $0004 then
    Result := 'zh-CN'
  else
    Result := 'en';
end;

function NormLang(const S: string): string;
var
  v: string;
begin
  v := LowerCase(Trim(S));
  if (v = 'en') or (v = 'en-us') or (v = 'en-gb') then
    Result := 'en'
  else if (v = 'zh') or (v = 'zh-cn') or (v = 'zh-hans') then
    Result := 'zh-CN'
  else
    Result := '';
end;

function UiLoc(const Lang, Zh, En: string): string;
begin
  if NormLang(Lang) = 'en' then
    Result := En
  else
    Result := Zh;
end;

function CmdValueGlobal(const Key: string): string;
var
  i: Integer;
  arg, prefix: string;
begin
  Result := '';
  prefix := '--' + LowerCase(Key) + '=';
  for i := 1 to ParamCount do
    begin
      arg := ParamStr(i);
      if LowerCase(Copy(arg, 1, Length(prefix))) = prefix then
        Exit(Copy(arg, Length(prefix) + 1, MaxInt));
      if (i < ParamCount) and (LowerCase(arg) = '--' + LowerCase(Key)) then
        Exit(ParamStr(i + 1));
    end;
end;

function UiLoadLang(const FormKey: string; out Lang: string): Boolean;
var
  ini: TIniFile;
  v: string;
begin
  Result := False;
  Lang := UiSystemDefaultLang;
  v := NormLang(CmdValueGlobal('lang'));
  if v <> '' then
    begin
      Lang := v;
      Exit(True);
    end;
  if FileExists(UiIniPath) then
    try
      ini := TIniFile.Create(UiIniPath);
      try
        v := NormLang(ini.ReadString('ui', 'lang', ''));
        if v <> '' then
          begin
            Lang := v;
            Result := True;
          end;
      finally
        ini.Free;
      end;
    except
    end;
end;

procedure UiSaveLang(const FormKey, Lang: string; out Saved: Boolean);
var
  ini: TIniFile;
begin
  Saved := False;
  try
    ini := TIniFile.Create(UiIniPath);
    try
      ini.WriteString('ui', 'lang', NormLang(Lang));
      Saved := True;
    finally
      ini.Free;
    end;
  except
  end;
end;

procedure UiStylePrimary(Btn: TButton);
begin
  ZPaintFlat(Btn, TKTheme(False), zbPrimary, True, False, False);
end;

procedure UiStyleSecondary(Btn: TButton);
begin
  ZPaintFlat(Btn, TKTheme(False), zbSecondary, True, False, False);
end;

procedure UiStyleDanger(Btn: TButton);
begin
  ZPaintFlat(Btn, TKTheme(False), zbDanger, True, False, False);
end;

procedure UiStyleLang(Btn: TButton; Active: Boolean);
begin
  ZPaintFlat(Btn, TKTheme(False), zbSubtle, True, Active, False);
end;

end.
