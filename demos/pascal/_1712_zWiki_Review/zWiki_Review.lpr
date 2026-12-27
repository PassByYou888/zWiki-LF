program zWiki_Review;
{ ============================================================================
  _1712_zWiki_Review - review queue workbench for zWiki-LF external
  submissions.  Pairs with zWikiReview.Form.lfm (Lazarus form designer).
  ============================================================================ }
{$mode delphi}{$H+}{$CODEPAGE UTF8}
{$R 'appicon.res'}

uses
  Interfaces, Forms, zWikiReview.Form;
{$R *.res}

begin
  Application.Scaled := True;
  Application.Title := 'zWiki-LF Review';
  RequireDerivedFormResource := True;
  Application.Initialize;
  Application.CreateForm(TfrmWikiReview, frmWikiReview);
  Application.Run;
end.