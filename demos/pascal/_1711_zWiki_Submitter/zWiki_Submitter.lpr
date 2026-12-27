program zWiki_Submitter;
{ ============================================================================
  _1711_zWiki_Submitter - external tool-flow submission console for zWiki-LF.
  Pairs with zWikiSubmitter.Form.lfm (Lazarus form designer).
  ============================================================================ }
{$mode delphi}{$H+}{$CODEPAGE UTF8}
{$R 'appicon.res'}

uses
  Interfaces, Forms, zWikiSubmitter.Form;
{$R *.res}

begin
  Application.Scaled := True;
  Application.Title := 'zWiki-LF Submitter';
  RequireDerivedFormResource := True;
  Application.Initialize;
  Application.CreateForm(TfrmWikiSubmitter, frmWikiSubmitter);
  Application.Run;
end.