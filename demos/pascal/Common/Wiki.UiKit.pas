unit Wiki.UiKit;
{ ============================================================================
  Wiki.UiKit - shared v0.7 desktop visual tokens, language persistence and
  flat-button helpers for zWiki Studio / Submitter / Review (LCL).

  All layout stays in each form's .lfm; this unit only supplies colours,
  bilingual lookup and persisted ui language (%LOCALAPPDATA%\zWiki-LF\desktop_ui.ini).
  ============================================================================ }
{$mode delphi}{$H+}
{$CODEPAGE UTF8}

interface

uses
  SysUtils, Classes, Controls, Forms, StdCtrls, Buttons, Graphics, IniFiles, Windows;

function UiLoc(const Lang, Zh, En: string): string;
function UiLoadLang(const FormKey: string; out Lang: string): Boolean;
procedure UiSaveLang(const FormKey, Lang: string; out Saved: Boolean);
procedure UiStylePrimary(Btn: TButton);
procedure UiStyleSecondary(Btn: TButton);
procedure UiStyleDanger(Btn: TButton);
procedure UiStyleLang(Btn: TButton; Active: Boolean);

const
  UI_COLOR_BG = $00F6F7FB;       { #F6F7FB }
  UI_COLOR_CARD = $00FFFFFF;     { #FFFFFF }
  UI_COLOR_BORDER = $00EBE7E5;   { #E5E7EB }
  UI_COLOR_ACCENT = $00E5464F;   { #4F46E5 indigo }
  UI_COLOR_OK = $008A5A16;       { #165A8A teal-blue }
  UI_COLOR_DANGER = $002626DC;   { #DC2626 red }

implementation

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


procedure SetFlat(Btn: TButton; Bg, Fg: TColor; Bold: Boolean);
begin
  if Btn = nil then
    Exit;
  Btn.Font.Color := Fg;
  if Bold then
    Btn.Font.Style := [fsBold]
  else
    Btn.Font.Style := [];
end;

procedure UiStylePrimary(Btn: TButton);
begin
  SetFlat(Btn, UI_COLOR_ACCENT, UI_COLOR_ACCENT, True);
end;

procedure UiStyleSecondary(Btn: TButton);
begin
  SetFlat(Btn, UI_COLOR_CARD, UI_COLOR_ACCENT, True);
end;

procedure UiStyleDanger(Btn: TButton);
begin
  SetFlat(Btn, UI_COLOR_DANGER, UI_COLOR_DANGER, True);
end;

procedure UiStyleLang(Btn: TButton; Active: Boolean);
begin
  if Active then
    SetFlat(Btn, UI_COLOR_ACCENT, UI_COLOR_ACCENT, True)
  else
    SetFlat(Btn, UI_COLOR_CARD, $008B7464, False);
end;

end.