program zWiki_Studio;
{ ============================================================================
  _1710_zWiki_Studio - LCL GUI demo for the zWiki-LF service (App "Wiki").

  The window layout is designed in zWikiStudio.Form.lfm (Lazarus form
  designer) and paired with zWikiStudio.Form.pas.
  ============================================================================ }
{$mode delphi}{$H+}{$CODEPAGE UTF8}
{$R 'appicon.res'}

uses
  SysUtils, Classes, Interfaces, Forms, zWikiStudio.Form;
{$R *.res}

procedure BootFail(const S: string);
var
  fs: TFileStream;
  b: TBytes;
  p: string;
begin
  try
    p := ExtractFilePath(ParamStr(0)) + '1710_boot_error.txt';
    b := TEncoding.UTF8.GetBytes(S);
    fs := TFileStream.Create(p, fmCreate);
    try
      if Length(b) > 0 then fs.WriteBuffer(b[0], Length(b));
    finally
      fs.Free;
    end;
  except
  end;
end;

begin
  try
    Application.Scaled := True;
    Application.Title := 'zWiki-LF Studio';
    RequireDerivedFormResource := True;
    Application.Initialize;
    Application.CreateForm(TfrmWikiStudio, frmWikiStudio);
    Application.Run;
  except
    on E: Exception do
      BootFail('EXCEPTION: ' + E.ClassName + ': ' + E.Message + #13#10);
  end;
end.