unit Wiki.Types;
{ ============================================================================
  Wiki.Types - value types shared by every unit of the zWiki-LF Pascal
  interface (App "Wiki", HTTP endpoint http://127.0.0.1:8790, slim core
  v0.11: Flask+SQLite backend + standard MCP endpoint /mcp for Z-AgentHub).

  Nothing here knows about a transport or a GUI, so the unit compiles
  unchanged under Delphi and FPC/Lazarus.
  ============================================================================ }
{$IFDEF FPC}
  {$MODE DELPHI}
{$ENDIF FPC}

interface

uses
  SysUtils, Classes,
  Z.Core, Z.PascalStrings, Z.UPascalStrings;

const
  WIKI_SERVICE_NAME       = 'zWiki-LF';
  WIKI_SERVICE_APP_NAME   = 'Wiki';
  WIKI_DEFAULT_ENDPOINT   = 'http://127.0.0.1:8790';
  WIKI_PROTOCOL_VERSION   = 1;
  WIKI_SERVICE_VERSION    = '0.11.0';

  WIKI_API_INFO        = 'wiki.info';
  WIKI_API_HEALTH      = 'wiki.health';
  WIKI_API_PING        = 'wiki.ping';
  WIKI_API_BYE         = 'wiki.bye';
  WIKI_API_SHUTDOWN    = 'wiki.shutdown';
  WIKI_API_GET         = 'wiki.get';
  WIKI_API_LIST        = 'wiki.list';
  WIKI_API_SEARCH      = 'wiki.search';
  WIKI_API_PUT         = 'wiki.put';
  WIKI_API_DELETE      = 'wiki.delete';
  WIKI_API_SUBMIT      = 'wiki.submit';
  WIKI_API_INGEST      = 'wiki.ingest';
  WIKI_API_SUBMISSIONS = 'wiki.submissions';
  WIKI_API_SUBMISSION  = 'wiki.submission';
  WIKI_API_REVIEW      = 'wiki.review';
  WIKI_API_HISTORY     = 'wiki.history';
  WIKI_API_DIFF        = 'wiki.diff';
  WIKI_API_STATS       = 'wiki.stats';
  WIKI_API_RECENT      = 'wiki.recent';

  WIKI_TIMEOUT_FAST_MS    = 15000;
  WIKI_TIMEOUT_INFO_MS    = 15000;
  WIKI_TIMEOUT_CALL_MS    = 30000;
  WIKI_TIMEOUT_LIST_MS    = 30000;
  WIKI_TIMEOUT_SUBMIT_MS  = 30000;
  WIKI_TIMEOUT_STARTUP_MS = 60000;

  WIKI_EXIT_NOT_READY = 3;

  WIKI_ERROR_NOT_READY     = 'SERVICE_NOT_READY';
  WIKI_ERROR_NOT_FOUND     = 'NOT_FOUND';
  WIKI_ERROR_INVALID_ARG   = 'INVALID_ARGUMENT';

type
  TWIKIServiceInfo = record
    Ok: Boolean;
    Service: TPascalString;
    Version: TPascalString;
    App: TPascalString;
    Endpoint: TPascalString;
    Backend: TPascalString;
    WebUrl: TPascalString;
    DbPath: TPascalString;
    Pages: Integer;
    Revisions: Integer;
    Pending: Integer;
    Approved: Integer;
    Rejected: Integer;
    Clients: Integer;
    RawJSON: TPascalString;
    ErrorCode: TPascalString;
    ErrorMessage: TPascalString;
    function Summary: TPascalString;
  end;

  TWIKIHealth = record
    Ok: Boolean;
    Status: TPascalString;
    DbOk: Boolean;
    Pages: Integer;
    Revisions: Integer;
    Pending: Integer;
    UptimeS: Double;
    ErrorCode: TPascalString;
    ErrorMessage: TPascalString;
    RawJSON: TPascalString;
    function Summary: TPascalString;
  end;

  TWIKIPage = record
    Ok: Boolean;
    Found: Boolean;
    Slug: TPascalString;
    Title: TPascalString;
    Content: TPascalString;
    SummaryText: TPascalString;
    Category: TPascalString;
    Tags: TPascalString;       { comma separated, e.g. "首页, 入门" }
    Author: TPascalString;
    Source: TPascalString;
    Protected_: Boolean;
    CurrentRev: Integer;
    CreatedAt: TPascalString;
    UpdatedAt: TPascalString;
    Backlinks: Integer;
    Excerpt: TPascalString;
    RawJSON: TPascalString;
    ErrorCode: TPascalString;
    ErrorMessage: TPascalString;
    function Summary: TPascalString;
  end;

  TWIKIPageList = record
    Ok: Boolean;
    Total: Integer;
    Limit: Integer;
    Offset: Integer;
    PagesJson: TPascalString;   { JSON array text of page summaries }
    RawJSON: TPascalString;
    ErrorCode: TPascalString;
    ErrorMessage: TPascalString;
    function Summary: TPascalString;
  end;

  TWIKISearchResult = record
    Ok: Boolean;
    Query: TPascalString;
    Total: Integer;
    ResultsJson: TPascalString; { JSON array text of hits }
    RawJSON: TPascalString;
    ErrorCode: TPascalString;
    ErrorMessage: TPascalString;
    function Summary: TPascalString;
  end;

  TWIKISaveResult = record
    Ok: Boolean;
    Slug: TPascalString;
    Title: TPascalString;
    Rev: Integer;
    Created: Boolean;
    Changed: Boolean;
    RawJSON: TPascalString;
    ErrorCode: TPascalString;
    ErrorMessage: TPascalString;
    function Summary: TPascalString;
  end;

  TWIKISubmission = record
    Ok: Boolean;
    Id: Integer;
    Duplicate: Boolean;
    Status: TPascalString;
    Title: TPascalString;
    Source: TPascalString;
    Author: TPascalString;
    TargetSlug: TPascalString;
    Summary_: TPascalString;
    CreatedAt: TPascalString;
    RawJSON: TPascalString;
    ErrorCode: TPascalString;
    ErrorMessage: TPascalString;
    function Summary: TPascalString;
  end;

  TWIKISubmissionDetail = record
    Ok: Boolean;
    Id: Integer;
    Status: TPascalString;
    Title: TPascalString;
    Source: TPascalString;
    Author: TPascalString;
    Content: TPascalString;
    Summary_: TPascalString;
    Tags: TPascalString;
    Url: TPascalString;
    Category: TPascalString;
    TargetSlug: TPascalString;
    CreatedAt: TPascalString;
    RawJSON: TPascalString;
    ErrorCode: TPascalString;
    ErrorMessage: TPascalString;
    function Summary: TPascalString;
  end;

  TWIKISubmissionList = record
    Ok: Boolean;
    Pending: Integer;
    Approved: Integer;
    Rejected: Integer;
    SubmissionsJson: TPascalString; { JSON array text of submissions }
    RawJSON: TPascalString;
    ErrorCode: TPascalString;
    ErrorMessage: TPascalString;
    function Summary: TPascalString;
  end;

  TWIKIReviewResult = record
    Ok: Boolean;
    Id: Integer;
    Status: TPascalString;
    Reviewer: TPascalString;
    Slug: TPascalString;
    Rev: Integer;
    Created: Boolean;
    RawJSON: TPascalString;
    ErrorCode: TPascalString;
    ErrorMessage: TPascalString;
    function Summary: TPascalString;
  end;

  TWIKIHistoryResult = record
    Ok: Boolean;
    Slug: TPascalString;
    Revs: Integer;
    HistoryJson: TPascalString; { JSON array text of revisions }
    RawJSON: TPascalString;
    ErrorCode: TPascalString;
    ErrorMessage: TPascalString;
    function Summary: TPascalString;
  end;

  TWIKIDiffResult = record
    Ok: Boolean;
    Slug: TPascalString;
    Title: TPascalString;
    FromRev: Integer;
    ToRev: Integer;
    Added: Integer;
    Removed: Integer;
    Identical: Boolean;
    DiffText: TPascalString;
    RawJSON: TPascalString;
    ErrorCode: TPascalString;
    ErrorMessage: TPascalString;
    function Summary: TPascalString;
  end;

  TWIKIIngestResult = record
    Ok: Boolean;
    Accepted: Integer;
    Duplicate: Integer;
    Rejected: Integer;
    ResultJson: TPascalString;  { full data object JSON }
    RawJSON: TPascalString;
    ErrorCode: TPascalString;
    ErrorMessage: TPascalString;
    function Summary: TPascalString;
  end;

  TWIKIStatsResult = record
    Ok: Boolean;
    Pages: Integer;
    Revisions: Integer;
    Pending: Integer;
    Approved: Integer;
    Rejected: Integer;
    Activity: Integer;
    RawJSON: TPascalString;
    ErrorCode: TPascalString;
    ErrorMessage: TPascalString;
    function Summary: TPascalString;
  end;

  TWIKIDeleteResult = record
    Ok: Boolean;
    Slug: TPascalString;
    Deleted: Boolean;
    RawJSON: TPascalString;
    ErrorCode: TPascalString;
    ErrorMessage: TPascalString;
    function Summary: TPascalString;
  end;

  TWIKIBoolResult = record
    Ok: Boolean;
    Pong: Boolean;
    RawJSON: TPascalString;
    ErrorCode: TPascalString;
    ErrorMessage: TPascalString;
    function Summary: TPascalString;
  end;

implementation

function TWIKIServiceInfo.Summary: TPascalString;
begin
  if not Ok then
    begin
      Result := 'INFO FAILED: ' + ErrorCode + ': ' + ErrorMessage;
      Exit;
    end;
  Result := 'zWiki-LF ' + Version + '  app=' + App + '  endpoint=' + Endpoint +
    '  pages=' + IntToStr(Pages) + '  revisions=' + IntToStr(Revisions) +
    '  pending=' + IntToStr(Pending) + '  web=' + WebUrl;
end;

function TWIKIHealth.Summary: TPascalString;
begin
  if not Ok then
    begin
      Result := 'HEALTH FAILED: ' + ErrorCode + ': ' + ErrorMessage;
      Exit;
    end;
  Result := 'status=' + Status + ' db_ok=' + BoolToStr(DbOk, True) +
    ' pages=' + IntToStr(Pages) + ' revisions=' + IntToStr(Revisions) +
    ' pending=' + IntToStr(Pending) + ' uptime=' + FormatFloat('0.0', UptimeS) + 's';
end;

function TWIKIPage.Summary: TPascalString;
begin
  if not Ok then
    begin
      Result := 'GET FAILED: ' + ErrorCode + ': ' + ErrorMessage;
      Exit;
    end;
  Result := 'r' + IntToStr(CurrentRev) + ' "' + Title + '" (' + Slug + ')  ' +
    IntToStr(Content.Len) + ' chars  author=' + Author + '  source=' + Source;
end;

function TWIKIPageList.Summary: TPascalString;
begin
  if not Ok then
    begin
      Result := 'LIST FAILED: ' + ErrorCode + ': ' + ErrorMessage;
      Exit;
    end;
  Result := 'pages total=' + IntToStr(Total) + '  returned limit=' + IntToStr(Limit);
end;

function TWIKISearchResult.Summary: TPascalString;
begin
  if not Ok then
    begin
      Result := 'SEARCH FAILED: ' + ErrorCode + ': ' + ErrorMessage;
      Exit;
    end;
  Result := 'search "' + Query + '": ' + IntToStr(Total) + ' hit(s)';
end;

function TWIKISaveResult.Summary: TPascalString;
begin
  if not Ok then
    begin
      Result := 'PUT FAILED: ' + ErrorCode + ': ' + ErrorMessage;
      Exit;
    end;
  if Created then
    Result := 'created ' + Slug + ' r' + IntToStr(Rev)
  else if Changed then
    Result := 'updated ' + Slug + ' r' + IntToStr(Rev)
  else
    Result := 'unchanged ' + Slug + ' r' + IntToStr(Rev);
end;

function TWIKISubmission.Summary: TPascalString;
begin
  if not Ok then
    begin
      Result := 'SUBMIT FAILED: ' + ErrorCode + ': ' + ErrorMessage;
      Exit;
    end;
  if Duplicate then
    Result := 'duplicate submission #' + IntToStr(Id) + ' (' + Status + '): ' + Title
  else
    Result := 'submission #' + IntToStr(Id) + ' ' + Status + ' from ' + Source + ': ' + Title;
end;

function TWIKISubmissionDetail.Summary: TPascalString;
begin
  if not Ok then
    begin
      Result := 'SUBMISSION FAILED: ' + ErrorCode + ': ' + ErrorMessage;
      Exit;
    end;
  Result := '#' + IntToStr(Id) + ' [' + Status + '] ' + Title + '  from ' + Source +
    '  ' + IntToStr(Content.Len) + ' chars';
end;

function TWIKISubmissionList.Summary: TPascalString;
begin
  if not Ok then
    begin
      Result := 'SUBMISSIONS FAILED: ' + ErrorCode + ': ' + ErrorMessage;
      Exit;
    end;
  Result := 'pending=' + IntToStr(Pending) + ' approved=' + IntToStr(Approved) +
    ' rejected=' + IntToStr(Rejected);
end;

function TWIKIReviewResult.Summary: TPascalString;
begin
  if not Ok then
    begin
      Result := 'REVIEW FAILED: ' + ErrorCode + ': ' + ErrorMessage;
      Exit;
    end;
  if Status = 'approved' then
    Result := 'submission #' + IntToStr(Id) + ' approved -> ' + Slug + ' r' + IntToStr(Rev)
  else
    Result := 'submission #' + IntToStr(Id) + ' ' + Status + ' by ' + Reviewer;
end;

function TWIKIHistoryResult.Summary: TPascalString;
begin
  if not Ok then
    begin
      Result := 'HISTORY FAILED: ' + ErrorCode + ': ' + ErrorMessage;
      Exit;
    end;
  Result := 'history ' + Slug + ': ' + IntToStr(Revs) + ' revision(s)';
end;

function TWIKIDiffResult.Summary: TPascalString;
begin
  if not Ok then
    begin
      Result := 'DIFF FAILED: ' + ErrorCode + ': ' + ErrorMessage;
      Exit;
    end;
  Result := 'diff ' + Slug + ' r' + IntToStr(FromRev) + ' -> r' + IntToStr(ToRev) +
    '  +' + IntToStr(Added) + ' -' + IntToStr(Removed);
end;

function TWIKIIngestResult.Summary: TPascalString;
begin
  if not Ok then
    begin
      Result := 'INGEST FAILED: ' + ErrorCode + ': ' + ErrorMessage;
      Exit;
    end;
  Result := 'ingest accepted=' + IntToStr(Accepted) + ' duplicate=' + IntToStr(Duplicate) +
    ' rejected=' + IntToStr(Rejected);
end;

function TWIKIStatsResult.Summary: TPascalString;
begin
  if not Ok then
    begin
      Result := 'STATS FAILED: ' + ErrorCode + ': ' + ErrorMessage;
      Exit;
    end;
  Result := 'pages=' + IntToStr(Pages) + ' revisions=' + IntToStr(Revisions) +
    ' pending=' + IntToStr(Pending) + ' approved=' + IntToStr(Approved) +
    ' rejected=' + IntToStr(Rejected);
end;

function TWIKIDeleteResult.Summary: TPascalString;
begin
  if not Ok then
    begin
      Result := 'DELETE FAILED: ' + ErrorCode + ': ' + ErrorMessage;
      Exit;
    end;
  if Deleted then Result := 'deleted ' + Slug else Result := 'not deleted ' + Slug;
end;

function TWIKIBoolResult.Summary: TPascalString;
begin
  if not Ok then
    begin
      Result := 'CALL FAILED: ' + ErrorCode + ': ' + ErrorMessage;
      Exit;
    end;
  Result := 'pong=' + BoolToStr(Pong, True);
end;

end.
