unit Wiki.Protocol;
{ ============================================================================
  Wiki.Protocol - request builders and response parsers for the zWiki-LF
  v1 JSON envelope (wiki_lf_service.py, App "Wiki", protocol v1).

  Envelope (JSON objects, shown here without braces):
      success  ok=true, v=1, api, data, meta
      failure  ok=false, v=1, api, error.code, error.message, meta
  Parsers never raise: a malformed payload fills Ok=False with an error text.
  ============================================================================ }
{$IFDEF FPC}
  {$MODE DELPHI}
{$ENDIF FPC}

interface

uses
  SysUtils, Classes,
  Z.Core, Z.PascalStrings, Z.UPascalStrings, Z.Json, Z.UnicodeMixedLib, Z.ListEngine,
  Wiki.Types, Wiki.Json;

function WIKIWrapRequest(const Params: TZ_JsonObject; Seq: Integer = 0): TZ_JsonObject;

function WIKIEnvelopeOk(root: TZ_JsonObject): Boolean;
procedure WIKIReadError(root: TZ_JsonObject; out Code, Msg: TPascalString);

function WIKIParseInfo(root: TZ_JsonObject; const Raw: TPascalString): TWIKIServiceInfo;
function WIKIParseHealth(root: TZ_JsonObject; const Raw: TPascalString): TWIKIHealth;
function WIKIParsePage(root: TZ_JsonObject; const Raw: TPascalString): TWIKIPage;
function WIKIParsePageList(root: TZ_JsonObject; const Raw: TPascalString): TWIKIPageList;
function WIKIParseSearch(root: TZ_JsonObject; const Raw: TPascalString): TWIKISearchResult;
function WIKIParseSave(root: TZ_JsonObject; const Raw: TPascalString): TWIKISaveResult;
function WIKIParseSubmission(root: TZ_JsonObject; const Raw: TPascalString): TWIKISubmission;
function WIKIParseSubmissionDetail(root: TZ_JsonObject; const Raw: TPascalString): TWIKISubmissionDetail;
function WIKIParseSubmissionList(root: TZ_JsonObject; const Raw: TPascalString): TWIKISubmissionList;
function WIKIParseReview(root: TZ_JsonObject; const Raw: TPascalString): TWIKIReviewResult;
function WIKIParseHistory(root: TZ_JsonObject; const Raw: TPascalString): TWIKIHistoryResult;
function WIKIParseDiff(root: TZ_JsonObject; const Raw: TPascalString): TWIKIDiffResult;
function WIKIParseIngest(root: TZ_JsonObject; const Raw: TPascalString): TWIKIIngestResult;
function WIKIParseStats(root: TZ_JsonObject; const Raw: TPascalString): TWIKIStatsResult;
function WIKIParseDelete(root: TZ_JsonObject; const Raw: TPascalString): TWIKIDeleteResult;
function WIKIParseBool(root: TZ_JsonObject; const Raw: TPascalString): TWIKIBoolResult;

implementation

{ ---------------------------------------------------------------- builders }

function WIKIWrapRequest(const Params: TZ_JsonObject; Seq: Integer): TZ_JsonObject;
var
  inner: TZ_JsonString;
  dataObj: TZ_JsonObject;
begin
  Result := TZ_JsonObject.Create;
  Result.I['v'] := WIKI_PROTOCOL_VERSION;
  Result.I['seq'] := Seq;
  if Params = nil then
    Exit;
  inner := Params.ToJSONString(False);
  dataObj := Result.O['data'];
  dataObj.ParseText(inner, True);
end;

{ ---------------------------------------------------------------- envelope }

function WIKIEnvelopeOk(root: TZ_JsonObject): Boolean;
begin
  Result := (root <> nil) and WIKIGetB(root, 'ok', False);
end;

procedure WIKIReadError(root: TZ_JsonObject; out Code, Msg: TPascalString);
var
  err: TZ_JsonObject;
begin
  Code := '';
  Msg := '';
  if root = nil then
    Exit;
  err := WIKIObj(root, 'error');
  if err <> nil then
    begin
      Code := WIKIGetS(err, 'code');
      Msg := WIKIGetS(err, 'message');
      if WIKIGetS(err, 'detail') <> '' then
        Msg := Msg + ' [' + Copy(WIKIGetS(err, 'detail').Text, 1, 400) + ']';
    end
  else
    Msg := WIKIGetS(root, 'message');
end;

{ ----------------------------------------------------------- small helpers }

function DataObjOf(root: TZ_JsonObject): TZ_JsonObject;
begin
  Result := WIKIObj(root, 'data');
end;

function TagsText(arr: TZ_JsonArray): TPascalString;
var
  i: Integer;
  s: string;
begin
  s := '';
  if arr <> nil then
    for i := 0 to arr.Count - 1 do
      begin
        if i > 0 then
          s := s + ', ';
        s := s + arr.S[i];
      end;
  Result := s;
end;

{ ------------------------------------------------------------------ parsers }

function WIKIParseInfo(root: TZ_JsonObject; const Raw: TPascalString): TWIKIServiceInfo;
var
  d, st: TZ_JsonObject;
begin
  Result := Default(TWIKIServiceInfo);
  Result.RawJSON := Raw;
  if root = nil then
    begin
      Result.ErrorCode := 'BAD_RESPONSE';
      Result.ErrorMessage := 'empty response';
      Exit;
    end;
  if not WIKIEnvelopeOk(root) then
    begin
      WIKIReadError(root, Result.ErrorCode, Result.ErrorMessage);
      Exit;
    end;
  d := DataObjOf(root);
  st := WIKIObj(d, 'stats');
  Result.Ok := True;
  Result.Service := WIKIGetS(d, 'service');
  Result.Version := WIKIGetS(d, 'version');
  Result.App := WIKIGetS(d, 'app');
  Result.Endpoint := WIKIGetS(d, 'endpoint');
  Result.Backend := WIKIGetS(d, 'backend');
  Result.WebUrl := WIKIGetS(d, 'web_url');
  Result.DbPath := WIKIGetS(d, 'db_path');
  Result.Clients := WIKIGetI(d, 'clients', 0);
  Result.Pages := WIKIGetI(st, 'pages', 0);
  Result.Revisions := WIKIGetI(st, 'revisions', 0);
  Result.Pending := WIKIGetI(st, 'pending', 0);
  Result.Approved := WIKIGetI(st, 'approved', 0);
  Result.Rejected := WIKIGetI(st, 'rejected', 0);
end;

function WIKIParseHealth(root: TZ_JsonObject; const Raw: TPascalString): TWIKIHealth;
var
  d: TZ_JsonObject;
begin
  Result := Default(TWIKIHealth);
  Result.RawJSON := Raw;
  if root = nil then
    begin
      Result.ErrorCode := 'BAD_RESPONSE';
      Result.ErrorMessage := 'empty response';
      Exit;
    end;
  if not WIKIEnvelopeOk(root) then
    begin
      WIKIReadError(root, Result.ErrorCode, Result.ErrorMessage);
      Exit;
    end;
  d := DataObjOf(root);
  Result.Ok := True;
  Result.Status := WIKIGetS(d, 'status');
  Result.DbOk := WIKIGetB(d, 'db_ok', False);
  Result.Pages := WIKIGetI(d, 'pages', 0);
  Result.Revisions := WIKIGetI(d, 'revisions', 0);
  Result.Pending := WIKIGetI(d, 'pending', 0);
  Result.UptimeS := WIKIGetF(d, 'uptime_s', 0);
end;

function WIKIParsePage(root: TZ_JsonObject; const Raw: TPascalString): TWIKIPage;
var
  d: TZ_JsonObject;
  bl: TZ_JsonArray;
begin
  Result := Default(TWIKIPage);
  Result.RawJSON := Raw;
  if root = nil then
    begin
      Result.ErrorCode := 'BAD_RESPONSE';
      Result.ErrorMessage := 'empty response';
      Exit;
    end;
  if not WIKIEnvelopeOk(root) then
    begin
      WIKIReadError(root, Result.ErrorCode, Result.ErrorMessage);
      Exit;
    end;
  d := DataObjOf(root);
  Result.Ok := True;
  Result.Found := True;
  Result.Slug := WIKIGetS(d, 'slug');
  Result.Title := WIKIGetS(d, 'title');
  Result.Content := WIKIGetS(d, 'content');
  Result.SummaryText := WIKIGetS(d, 'summary');
  Result.Category := WIKIGetS(d, 'category');
  Result.Tags := TagsText(WIKIArr(d, 'tags'));
  Result.Author := WIKIGetS(d, 'author');
  Result.Source := WIKIGetS(d, 'source');
  Result.Protected_ := WIKIGetB(d, 'protected', False);
  Result.CurrentRev := WIKIGetI(d, 'current_rev', 0);
  Result.CreatedAt := WIKIGetS(d, 'created_at');
  Result.UpdatedAt := WIKIGetS(d, 'updated_at');
  Result.Excerpt := WIKIGetS(d, 'excerpt');
  bl := WIKIArr(d, 'backlinks');
  if bl <> nil then
    Result.Backlinks := bl.Count
  else
    Result.Backlinks := 0;
end;

function WIKIParsePageList(root: TZ_JsonObject; const Raw: TPascalString): TWIKIPageList;
var
  d: TZ_JsonObject;
begin
  Result := Default(TWIKIPageList);
  Result.RawJSON := Raw;
  if root = nil then
    begin
      Result.ErrorCode := 'BAD_RESPONSE';
      Result.ErrorMessage := 'empty response';
      Exit;
    end;
  if not WIKIEnvelopeOk(root) then
    begin
      WIKIReadError(root, Result.ErrorCode, Result.ErrorMessage);
      Exit;
    end;
  d := DataObjOf(root);
  Result.Ok := True;
  Result.Total := WIKIGetI(d, 'total', 0);
  Result.Limit := WIKIGetI(d, 'limit', 0);
  Result.Offset := WIKIGetI(d, 'offset', 0);
  Result.PagesJson := WIKIJsonArrayText(WIKIArr(d, 'pages'));
end;

function WIKIParseSearch(root: TZ_JsonObject; const Raw: TPascalString): TWIKISearchResult;
var
  d: TZ_JsonObject;
begin
  Result := Default(TWIKISearchResult);
  Result.RawJSON := Raw;
  if root = nil then
    begin
      Result.ErrorCode := 'BAD_RESPONSE';
      Result.ErrorMessage := 'empty response';
      Exit;
    end;
  if not WIKIEnvelopeOk(root) then
    begin
      WIKIReadError(root, Result.ErrorCode, Result.ErrorMessage);
      Exit;
    end;
  d := DataObjOf(root);
  Result.Ok := True;
  Result.Query := WIKIGetS(d, 'query');
  Result.Total := WIKIGetI(d, 'total', 0);
  Result.ResultsJson := WIKIJsonArrayText(WIKIArr(d, 'results'));
end;

function WIKIParseSave(root: TZ_JsonObject; const Raw: TPascalString): TWIKISaveResult;
var
  d: TZ_JsonObject;
begin
  Result := Default(TWIKISaveResult);
  Result.RawJSON := Raw;
  if root = nil then
    begin
      Result.ErrorCode := 'BAD_RESPONSE';
      Result.ErrorMessage := 'empty response';
      Exit;
    end;
  if not WIKIEnvelopeOk(root) then
    begin
      WIKIReadError(root, Result.ErrorCode, Result.ErrorMessage);
      Exit;
    end;
  d := DataObjOf(root);
  Result.Ok := True;
  Result.Slug := WIKIGetS(d, 'slug');
  Result.Title := WIKIGetS(d, 'title');
  Result.Rev := WIKIGetI(d, 'rev', 0);
  Result.Created := WIKIGetB(d, 'created', False);
  Result.Changed := WIKIGetB(d, 'changed', False);
end;

function WIKIParseSubmission(root: TZ_JsonObject; const Raw: TPascalString): TWIKISubmission;
var
  d, s: TZ_JsonObject;
begin
  Result := Default(TWIKISubmission);
  Result.RawJSON := Raw;
  if root = nil then
    begin
      Result.ErrorCode := 'BAD_RESPONSE';
      Result.ErrorMessage := 'empty response';
      Exit;
    end;
  if not WIKIEnvelopeOk(root) then
    begin
      WIKIReadError(root, Result.ErrorCode, Result.ErrorMessage);
      Exit;
    end;
  d := DataObjOf(root);
  s := WIKIObj(d, 'submission');
  Result.Ok := True;
  Result.Duplicate := WIKIGetB(d, 'duplicate', False);
  if s <> nil then
    begin
      Result.Id := WIKIGetI(s, 'id', 0);
      Result.Status := WIKIGetS(s, 'status');
      Result.Title := WIKIGetS(s, 'title');
      Result.Source := WIKIGetS(s, 'source');
      Result.Author := WIKIGetS(s, 'author');
      Result.TargetSlug := WIKIGetS(s, 'target_slug');
      Result.Summary_ := WIKIGetS(s, 'summary');
      Result.CreatedAt := WIKIGetS(s, 'created_at');
    end;
end;

function WIKIParseSubmissionDetail(root: TZ_JsonObject; const Raw: TPascalString): TWIKISubmissionDetail;
var
  d, s: TZ_JsonObject;
begin
  Result := Default(TWIKISubmissionDetail);
  Result.RawJSON := Raw;
  if root = nil then
    begin
      Result.ErrorCode := 'BAD_RESPONSE';
      Result.ErrorMessage := 'empty response';
      Exit;
    end;
  if not WIKIEnvelopeOk(root) then
    begin
      WIKIReadError(root, Result.ErrorCode, Result.ErrorMessage);
      Exit;
    end;
  d := DataObjOf(root);
  s := WIKIObj(d, 'submission');
  Result.Ok := True;
  if s <> nil then
    begin
      Result.Id := WIKIGetI(s, 'id', 0);
      Result.Status := WIKIGetS(s, 'status');
      Result.Title := WIKIGetS(s, 'title');
      Result.Source := WIKIGetS(s, 'source');
      Result.Author := WIKIGetS(s, 'author');
      Result.Content := WIKIGetS(s, 'content');
      Result.Summary_ := WIKIGetS(s, 'summary');
      Result.Tags := TagsText(WIKIArr(s, 'tags'));
      Result.Url := WIKIGetS(s, 'url');
      Result.Category := WIKIGetS(s, 'category');
      Result.TargetSlug := WIKIGetS(s, 'target_slug');
      Result.CreatedAt := WIKIGetS(s, 'created_at');
    end;
end;

function WIKIParseSubmissionList(root: TZ_JsonObject; const Raw: TPascalString): TWIKISubmissionList;
var
  d, c: TZ_JsonObject;
begin
  Result := Default(TWIKISubmissionList);
  Result.RawJSON := Raw;
  if root = nil then
    begin
      Result.ErrorCode := 'BAD_RESPONSE';
      Result.ErrorMessage := 'empty response';
      Exit;
    end;
  if not WIKIEnvelopeOk(root) then
    begin
      WIKIReadError(root, Result.ErrorCode, Result.ErrorMessage);
      Exit;
    end;
  d := DataObjOf(root);
  c := WIKIObj(d, 'counts');
  Result.Ok := True;
  Result.Pending := WIKIGetI(c, 'pending', 0);
  Result.Approved := WIKIGetI(c, 'approved', 0);
  Result.Rejected := WIKIGetI(c, 'rejected', 0);
  Result.SubmissionsJson := WIKIJsonArrayText(WIKIArr(d, 'submissions'));
end;

function WIKIParseReview(root: TZ_JsonObject; const Raw: TPascalString): TWIKIReviewResult;
var
  d: TZ_JsonObject;
begin
  Result := Default(TWIKIReviewResult);
  Result.RawJSON := Raw;
  if root = nil then
    begin
      Result.ErrorCode := 'BAD_RESPONSE';
      Result.ErrorMessage := 'empty response';
      Exit;
    end;
  if not WIKIEnvelopeOk(root) then
    begin
      WIKIReadError(root, Result.ErrorCode, Result.ErrorMessage);
      Exit;
    end;
  d := DataObjOf(root);
  Result.Ok := True;
  Result.Id := WIKIGetI(d, 'id', 0);
  Result.Status := WIKIGetS(d, 'status');
  Result.Reviewer := WIKIGetS(d, 'reviewer');
  Result.Slug := WIKIGetS(d, 'slug');
  Result.Rev := WIKIGetI(d, 'rev', 0);
  Result.Created := WIKIGetB(d, 'created', False);
end;

function WIKIParseHistory(root: TZ_JsonObject; const Raw: TPascalString): TWIKIHistoryResult;
var
  d: TZ_JsonObject;
  arr: TZ_JsonArray;
begin
  Result := Default(TWIKIHistoryResult);
  Result.RawJSON := Raw;
  if root = nil then
    begin
      Result.ErrorCode := 'BAD_RESPONSE';
      Result.ErrorMessage := 'empty response';
      Exit;
    end;
  if not WIKIEnvelopeOk(root) then
    begin
      WIKIReadError(root, Result.ErrorCode, Result.ErrorMessage);
      Exit;
    end;
  d := DataObjOf(root);
  arr := WIKIArr(d, 'history');
  Result.Ok := True;
  Result.Slug := WIKIGetS(d, 'slug');
  if arr <> nil then
    Result.Revs := arr.Count
  else
    Result.Revs := 0;
  Result.HistoryJson := WIKIJsonArrayText(arr);
end;

function WIKIParseDiff(root: TZ_JsonObject; const Raw: TPascalString): TWIKIDiffResult;
var
  d: TZ_JsonObject;
begin
  Result := Default(TWIKIDiffResult);
  Result.RawJSON := Raw;
  if root = nil then
    begin
      Result.ErrorCode := 'BAD_RESPONSE';
      Result.ErrorMessage := 'empty response';
      Exit;
    end;
  if not WIKIEnvelopeOk(root) then
    begin
      WIKIReadError(root, Result.ErrorCode, Result.ErrorMessage);
      Exit;
    end;
  d := DataObjOf(root);
  Result.Ok := True;
  Result.Slug := WIKIGetS(d, 'slug');
  Result.Title := WIKIGetS(d, 'title');
  Result.FromRev := WIKIGetI(d, 'from_rev', 0);
  Result.ToRev := WIKIGetI(d, 'to_rev', 0);
  Result.Added := WIKIGetI(d, 'added', 0);
  Result.Removed := WIKIGetI(d, 'removed', 0);
  Result.Identical := WIKIGetB(d, 'identical', False);
  Result.DiffText := WIKIGetS(d, 'diff');
end;

function WIKIParseIngest(root: TZ_JsonObject; const Raw: TPascalString): TWIKIIngestResult;
var
  d: TZ_JsonObject;
begin
  Result := Default(TWIKIIngestResult);
  Result.RawJSON := Raw;
  if root = nil then
    begin
      Result.ErrorCode := 'BAD_RESPONSE';
      Result.ErrorMessage := 'empty response';
      Exit;
    end;
  if not WIKIEnvelopeOk(root) then
    begin
      WIKIReadError(root, Result.ErrorCode, Result.ErrorMessage);
      Exit;
    end;
  d := DataObjOf(root);
  Result.Ok := True;
  Result.Accepted := WIKIGetI(d, 'accepted', 0);
  Result.Duplicate := WIKIGetI(d, 'duplicate', 0);
  Result.Rejected := WIKIGetI(d, 'rejected', 0);
  if d <> nil then
    Result.ResultJson := d.ToJSONString(False)
  else
    Result.ResultJson := '';
end;

function WIKIParseStats(root: TZ_JsonObject; const Raw: TPascalString): TWIKIStatsResult;
var
  d: TZ_JsonObject;
begin
  Result := Default(TWIKIStatsResult);
  Result.RawJSON := Raw;
  if root = nil then
    begin
      Result.ErrorCode := 'BAD_RESPONSE';
      Result.ErrorMessage := 'empty response';
      Exit;
    end;
  if not WIKIEnvelopeOk(root) then
    begin
      WIKIReadError(root, Result.ErrorCode, Result.ErrorMessage);
      Exit;
    end;
  d := DataObjOf(root);
  Result.Ok := True;
  Result.Pages := WIKIGetI(d, 'pages', 0);
  Result.Revisions := WIKIGetI(d, 'revisions', 0);
  Result.Pending := WIKIGetI(d, 'pending', 0);
  Result.Approved := WIKIGetI(d, 'approved', 0);
  Result.Rejected := WIKIGetI(d, 'rejected', 0);
  Result.Activity := WIKIGetI(d, 'activity', 0);
end;

function WIKIParseDelete(root: TZ_JsonObject; const Raw: TPascalString): TWIKIDeleteResult;
var
  d: TZ_JsonObject;
begin
  Result := Default(TWIKIDeleteResult);
  Result.RawJSON := Raw;
  if root = nil then
    begin
      Result.ErrorCode := 'BAD_RESPONSE';
      Result.ErrorMessage := 'empty response';
      Exit;
    end;
  if not WIKIEnvelopeOk(root) then
    begin
      WIKIReadError(root, Result.ErrorCode, Result.ErrorMessage);
      Exit;
    end;
  d := DataObjOf(root);
  Result.Ok := True;
  Result.Slug := WIKIGetS(d, 'slug');
  Result.Deleted := WIKIGetB(d, 'deleted', False);
end;

function WIKIParseBool(root: TZ_JsonObject; const Raw: TPascalString): TWIKIBoolResult;
var
  d: TZ_JsonObject;
begin
  Result := Default(TWIKIBoolResult);
  Result.RawJSON := Raw;
  if root = nil then
    begin
      Result.ErrorCode := 'BAD_RESPONSE';
      Result.ErrorMessage := 'empty response';
      Exit;
    end;
  if not WIKIEnvelopeOk(root) then
    begin
      WIKIReadError(root, Result.ErrorCode, Result.ErrorMessage);
      Exit;
    end;
  d := DataObjOf(root);
  Result.Ok := True;
  Result.Pong := WIKIGetB(d, 'pong', False);
end;

end.
