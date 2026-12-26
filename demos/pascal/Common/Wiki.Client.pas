unit Wiki.Client;
{ ============================================================================
  Wiki.Client - the Pascal side of the zWiki-LF wiki service (App "Wiki").

      Client := TWIKIClient.Create(WIKI_DEFAULT_ENDPOINT, WIKI_SERVICE_APP_NAME);
      try
        if Client.Connect then
          R := Client.GetPage('首页');
      finally
        Client.Free;
      end;

  Transport is the same proven pattern as zCrawl-LF / Caption.Client: a
  process-wide ref-counted LingoFuse mesh, a serialising critical section and
  UTF-8 JSON text carried through string-bytes handles.
  ============================================================================ }
{$IFDEF FPC}
  {$MODE DELPHI}
{$ENDIF FPC}

interface

uses
  SysUtils, Classes, SyncObjs,
  {$IFDEF MSWINDOWS}
  {$IFDEF FPC}Windows{$ELSE}Winapi.Windows{$ENDIF},
  {$ENDIF}
  Z.Core, Z.PascalStrings, Z.UPascalStrings, Z.Json, Z.UnicodeMixedLib, Z.ListEngine,
  lingofuse_import, lingofuse_helper,
  Wiki.Types, Wiki.Json, Wiki.Protocol;

type
  TWIKIClient = class(TCore_Object)
  private
    FEndpoint: string;
    FServiceApp: string;
    FLock: TCritical;
    FConnected: Boolean;
    FPreparedAttempt: Boolean;
    FQuiet: Boolean;
    FWarm: Boolean;
    FSeq: Integer;
    FLastError: TPascalString;
    FLastRaw: TPascalString;
    FCallCount: Integer;
    FTimeoutCount: Integer;
    function NextSeq: Integer;
    function CallBytes(const Api: string; const ReqBytes: TBytes; TimeoutMs: UInt64): TPascalString;
  public
    constructor Create(const Endpoint: string = WIKI_DEFAULT_ENDPOINT;
      const ServiceApp: string = WIKI_SERVICE_APP_NAME);
    destructor Destroy; override;

    function Connect(SettleMs: Integer = 0): Boolean;
    procedure Sync;
    procedure Disconnect;
    function WaitForApi(const ApiName: string; TimeoutMs: Integer = 15000): Boolean;
    function ServicePresent(TimeoutMs: Integer = 800): Boolean;
    function Ping(TimeoutMs: UInt64 = WIKI_TIMEOUT_INFO_MS): Boolean;

    function CallRaw(const Api: string; Request: TZ_JsonObject;
      TimeoutMs: UInt64 = WIKI_TIMEOUT_CALL_MS): TPascalString;
    function CallRawText(const Api: string; const RequestJson: TPascalString;
      TimeoutMs: UInt64 = WIKI_TIMEOUT_CALL_MS): TPascalString;
    function CallRawParams(const Api: string; const ParamsJson: TPascalString;
      TimeoutMs: UInt64 = WIKI_TIMEOUT_CALL_MS): TPascalString;

    function Info(TimeoutMs: UInt64 = WIKI_TIMEOUT_INFO_MS): TWIKIServiceInfo;
    function Health(TimeoutMs: UInt64 = WIKI_TIMEOUT_INFO_MS): TWIKIHealth;
    function Stats(TimeoutMs: UInt64 = WIKI_TIMEOUT_INFO_MS): TWIKIStatsResult;

    function GetPage(const SlugOrTitle: string; WithHistory: Boolean = False;
      TimeoutMs: UInt64 = WIKI_TIMEOUT_CALL_MS): TWIKIPage;
    function ListPages(Limit: Integer = 50; const Category: string = '';
      Offset: Integer = 0; TimeoutMs: UInt64 = WIKI_TIMEOUT_LIST_MS): TWIKIPageList;
    function Search(const Q: string; Limit: Integer = 20;
      TimeoutMs: UInt64 = WIKI_TIMEOUT_CALL_MS): TWIKISearchResult;
    function PutPage(const Title, Content: string;
      const Author: string = 'pascal'; const Tags: string = '';
      const Category: string = 'general'; const Summary: string = '';
      const Comment: string = 'pascal wiki.put'; const Slug: string = '';
      TimeoutMs: UInt64 = WIKI_TIMEOUT_CALL_MS): TWIKISaveResult;
    function DeletePage(const Slug: string; const Actor: string = 'pascal';
      TimeoutMs: UInt64 = WIKI_TIMEOUT_CALL_MS): TWIKIDeleteResult;

    function Submit(const Title, Content: string; const Source: string = 'pascal-client';
      const Author: string = 'pascal-tool'; const Summary: string = '';
      const Category: string = 'general'; const Tags: string = '';
      const Url: string = ''; const DedupeKey: string = '';
      const TargetSlug: string = '';
      TimeoutMs: UInt64 = WIKI_TIMEOUT_SUBMIT_MS): TWIKISubmission;
    function Ingest(const ItemsJson: TPascalString; const Source: string = 'pascal-crawler';
      const Author: string = 'pascal-crawler'; const Category: string = 'general';
      const Tags: string = ''; TimeoutMs: UInt64 = WIKI_TIMEOUT_LIST_MS): TWIKIIngestResult;
    function Submissions(const Status: string = 'pending'; Limit: Integer = 100;
      TimeoutMs: UInt64 = WIKI_TIMEOUT_LIST_MS): TWIKISubmissionList;
    function GetSubmission(Id: Integer;
      TimeoutMs: UInt64 = WIKI_TIMEOUT_CALL_MS): TWIKISubmissionDetail;
    function Review(Id: Integer; const Action: string;
      const Reviewer: string = 'pascal-reviewer'; const Note: string = '';
      TimeoutMs: UInt64 = WIKI_TIMEOUT_CALL_MS): TWIKIReviewResult;
    function History(const Slug: string;
      TimeoutMs: UInt64 = WIKI_TIMEOUT_CALL_MS): TWIKIHistoryResult;
    function Diff(const Slug: string; FromRev: Integer = 0; ToRev: Integer = 0;
      TimeoutMs: UInt64 = WIKI_TIMEOUT_CALL_MS): TWIKIDiffResult;

    function Bye(const Reason: string = 'client done';
      TimeoutMs: UInt64 = WIKI_TIMEOUT_FAST_MS): Boolean;
    function Shutdown: Boolean;

    property Connected: Boolean read FConnected;
    property Endpoint: string read FEndpoint;
    property ServiceApp: string read FServiceApp;
    property LastError: TPascalString read FLastError;
    property LastRaw: TPascalString read FLastRaw;
    property CallCount: Integer read FCallCount;
    property TimeoutCount: Integer read FTimeoutCount;
  end;

var
  { Process-wide mesh state (shared by every TWIKIClient in this process). }
  WIKIMeshPrepared: Boolean = False;
  WIKIMeshRefCount: Integer = 0;

implementation

const
  WIKI_CONNECT_WAIT_MS = 5000;
  WIKI_WARM_RETRIES = 24;
  WIKI_WARM_RETRY_DELAY_MS = 250;

function NowMs64: UInt64;
begin
{$IFDEF MSWINDOWS}
  Result := UInt64(GetTickCount64);
{$ELSE}
  Result := UInt64(Trunc(Now * 86400000));
{$ENDIF}
end;

function EscJson(const S: string): string;
var
  i: Integer;
  c: Char;
begin
  Result := '';
  for i := 1 to Length(S) do
    begin
      c := S[i];
      case c of
        '\': Result := Result + '\\';
        '"': Result := Result + '\"';
        #8: Result := Result + '\b';
        #9: Result := Result + '\t';
        #10: Result := Result + '\n';
        #12: Result := Result + '\f';
        #13: Result := Result + '\r';
      else
        if Ord(c) < 32 then
          Result := Result + '\u' + IntToHex(Ord(c), 4)
        else
          Result := Result + c;
      end;
    end;
end;

function MakeReqText(const ParamsJson: string; Seq: Integer): TPascalString;
begin
  Result := TPascalString('{"v":' + IntToStr(WIKI_PROTOCOL_VERSION) + ',"seq":' +
    IntToStr(Seq) + ',"data":' + ParamsJson + '}');
end;

constructor TWIKIClient.Create(const Endpoint, ServiceApp: string);
begin
  inherited Create;
  FEndpoint := Endpoint;
  FServiceApp := ServiceApp;
  FLock := TCritical.Create;
  FConnected := False;
  FPreparedAttempt := False;
  FQuiet := True;
  FWarm := True;
  FSeq := 0;
  FCallCount := 0;
  FTimeoutCount := 0;
end;

destructor TWIKIClient.Destroy;
begin
  if FConnected or FPreparedAttempt then
    Disconnect;
  DisposeObject(FLock);
  inherited Destroy;
end;

function TWIKIClient.NextSeq: Integer;
begin
  Inc(FSeq);
  Result := FSeq;
end;

function TWIKIClient.Connect(SettleMs: Integer): Boolean;
var
  t0: UInt64;
begin
  FLock.Acquire;
  try
    if FConnected then
      Exit(True);
    if WIKIMeshPrepared then
      begin
        Inc(WIKIMeshRefCount);
        FConnected := True;
        FWarm := False;
        Exit(True);
      end;

    LF.Set_Opt_Quiet(FQuiet);
    LF.Set_Opt_Wait_Connection_ReadyOk(False);
    LF.Set_Opt_Wait_Connection_Timeout(WIKI_CONNECT_WAIT_MS);
    LF.ResetPrepare;
    FPreparedAttempt := True;
    if LF.PrepareClient(FEndpoint, nil) < 0 then
      begin
        FLastError := 'LF_PrepareClient rejected the address: ' + FEndpoint;
        FPreparedAttempt := False;
        Exit(False);
      end;
    if not LF.PrepareDone then
      begin
        FLastError := 'LF_PrepareDone failed (service not running?): ' + FEndpoint;
        try
          LF.ExitMainThread;
        except
        end;
        try
          LF.Shutdown;
        except
        end;
        FPreparedAttempt := False;
        Exit(False);
      end;
    WIKIMeshPrepared := True;
    WIKIMeshRefCount := 1;
    if SettleMs > 0 then
      begin
        t0 := NowMs64;
        while (NowMs64 - t0) < UInt64(SettleMs) do
          begin
            LF.Sync;
            Sleep(20);
          end;
      end;
    FConnected := True;
    FWarm := True;
    FLastError := '';
    Result := True;
  finally
    FLock.Release;
  end;
end;

procedure TWIKIClient.Sync;
begin
  if FConnected then
    LF.Sync;
end;

procedure TWIKIClient.Disconnect;
begin
  FLock.Acquire;
  try
    if FConnected or FPreparedAttempt then
      begin
        if WIKIMeshRefCount > 1 then
          Dec(WIKIMeshRefCount)
        else
          begin
            try
              LF.ExitMainThread;
              LF.Shutdown;
            except
            end;
            WIKIMeshPrepared := False;
            WIKIMeshRefCount := 0;
          end;
        FConnected := False;
        FPreparedAttempt := False;
        FWarm := True;
      end;
  finally
    FLock.Release;
  end;
end;

function TWIKIClient.WaitForApi(const ApiName: string; TimeoutMs: Integer): Boolean;
var
  t0: UInt64;
begin
  Result := False;
  if not Connect then
    Exit;
  t0 := NowMs64;
  repeat
    LF.Sync;
    if LF.CheckApi(FServiceApp, ApiName) then
      Exit(True);
    Sleep(50);
  until (NowMs64 - t0) >= UInt64(TimeoutMs);
end;

function TWIKIClient.ServicePresent(TimeoutMs: Integer): Boolean;
var
  t0: UInt64;
begin
  Result := False;
  if not Connect then
    Exit;
  t0 := NowMs64;
  repeat
    LF.Sync;
    if LF.CheckApi(FServiceApp, WIKI_API_INFO) then
      Exit(True);
    Sleep(40);
  until (NowMs64 - t0) >= UInt64(TimeoutMs);
end;

function TWIKIClient.Ping(TimeoutMs: UInt64): Boolean;
var
  r: TWIKIBoolResult;
begin
  r := WIKIParseBool(WIKIParseText(CallRawText(WIKI_API_PING,
    MakeReqText('{"note":"ping"}', NextSeq), TimeoutMs)), LastRaw);
  Result := r.Ok and r.Pong;
end;

function TWIKIClient.CallBytes(const Api: string; const ReqBytes: TBytes;
  TimeoutMs: UInt64): TPascalString;
var
  hnd, res: LF.TDataHandle;
  resBytes: TBytes;
  attempt, attempts: Integer;
  isLeaving, gotIt: Boolean;
begin
  Result := '';
  if not Connect then
    Exit;

  isLeaving := SameText(Api, WIKI_API_SHUTDOWN);
  FLock.Acquire;
  try
    Inc(FCallCount);
    if FWarm and (not isLeaving) then
      attempts := WIKI_WARM_RETRIES
    else
      attempts := 1;
    gotIt := False;
    for attempt := 1 to attempts do
      begin
        if FWarm then
          LF.Sync;
        hnd := LF.TDataHandle.Create(Api);
        try
          hnd.WriteStringBytes(ReqBytes);
          res := LF.CallApp(FServiceApp, hnd, TimeoutMs);
          try
            if (res <> nil) and (res.Handle <> nil) then
              begin
                resBytes := res.ReadStringBytes();
                if Length(resBytes) > 0 then
                  begin
                    Result.Bytes := resBytes;
                    FLastRaw := Result;
                    FLastError := '';
                    gotIt := True;
                  end;
              end;
          finally
            if res <> nil then
              res.Free;
          end;
        finally
          hnd.Free;
        end;
        if gotIt then
          begin
            FWarm := False;
            Break;
          end;
        if attempt < attempts then
          Sleep(WIKI_WARM_RETRY_DELAY_MS);
      end;
    if not gotIt then
      begin
        Inc(FTimeoutCount);
        FLastError := 'call timed out or service vanished: ' + Api;
      end;
  finally
    FLock.Release;
  end;
end;

function TWIKIClient.CallRawText(const Api: string; const RequestJson: TPascalString;
  TimeoutMs: UInt64): TPascalString;
begin
  Result := CallBytes(Api, RequestJson.Bytes, TimeoutMs);
end;

function TWIKIClient.CallRaw(const Api: string; Request: TZ_JsonObject;
  TimeoutMs: UInt64): TPascalString;
begin
  Result := CallBytes(Api, WIKIJsonBytes(Request), TimeoutMs);
end;

function TWIKIClient.CallRawParams(const Api: string; const ParamsJson: TPascalString;
  TimeoutMs: UInt64): TPascalString;
begin
  Result := CallRawText(Api, MakeReqText(ParamsJson.Text, NextSeq), TimeoutMs);
end;

{ ------------------------------------------------------------ info / stats }

function TWIKIClient.Info(TimeoutMs: UInt64): TWIKIServiceInfo;
var
  raw: TPascalString;
  root: TZ_JsonObject;
begin
  raw := CallRawParams(WIKI_API_INFO, '{}', TimeoutMs);
  root := WIKIParseText(raw);
  try
    Result := WIKIParseInfo(root, raw);
  finally
    if root <> nil then
      DisposeObject(root);
  end;
end;

function TWIKIClient.Health(TimeoutMs: UInt64): TWIKIHealth;
var
  raw: TPascalString;
  root: TZ_JsonObject;
begin
  raw := CallRawParams(WIKI_API_HEALTH, '{}', TimeoutMs);
  root := WIKIParseText(raw);
  try
    Result := WIKIParseHealth(root, raw);
  finally
    if root <> nil then
      DisposeObject(root);
  end;
end;

function TWIKIClient.Stats(TimeoutMs: UInt64): TWIKIStatsResult;
var
  raw: TPascalString;
  root: TZ_JsonObject;
begin
  raw := CallRawParams(WIKI_API_STATS, '{}', TimeoutMs);
  root := WIKIParseText(raw);
  try
    Result := WIKIParseStats(root, raw);
  finally
    if root <> nil then
      DisposeObject(root);
  end;
end;

{ -------------------------------------------------------------------- pages }

function TWIKIClient.GetPage(const SlugOrTitle: string; WithHistory: Boolean;
  TimeoutMs: UInt64): TWIKIPage;
var
  p: string;
  raw: TPascalString;
  root: TZ_JsonObject;
begin
  p := '{"slug":"' + EscJson(SlugOrTitle) + '"';
  if WithHistory then
    p := p + ',"history":true';
  p := p + '}';
  raw := CallRawParams(WIKI_API_GET, TPascalString(p), TimeoutMs);
  root := WIKIParseText(raw);
  try
    Result := WIKIParsePage(root, raw);
  finally
    if root <> nil then
      DisposeObject(root);
  end;
end;

function TWIKIClient.ListPages(Limit: Integer; const Category: string;
  Offset: Integer; TimeoutMs: UInt64): TWIKIPageList;
var
  p: string;
  raw: TPascalString;
  root: TZ_JsonObject;
begin
  p := '{"limit":' + IntToStr(Limit) + ',"offset":' + IntToStr(Offset);
  if Category <> '' then
    p := p + ',"category":"' + EscJson(Category) + '"';
  p := p + '}';
  raw := CallRawParams(WIKI_API_LIST, TPascalString(p), TimeoutMs);
  root := WIKIParseText(raw);
  try
    Result := WIKIParsePageList(root, raw);
  finally
    if root <> nil then
      DisposeObject(root);
  end;
end;

function TWIKIClient.Search(const Q: string; Limit: Integer;
  TimeoutMs: UInt64): TWIKISearchResult;
var
  p: string;
  raw: TPascalString;
  root: TZ_JsonObject;
begin
  p := '{"q":"' + EscJson(Q) + '","limit":' + IntToStr(Limit) + '}';
  raw := CallRawParams(WIKI_API_SEARCH, TPascalString(p), TimeoutMs);
  root := WIKIParseText(raw);
  try
    Result := WIKIParseSearch(root, raw);
  finally
    if root <> nil then
      DisposeObject(root);
  end;
end;

function TWIKIClient.PutPage(const Title, Content, Author, Tags, Category,
  Summary, Comment, Slug: string; TimeoutMs: UInt64): TWIKISaveResult;
var
  p: string;
  raw: TPascalString;
  root: TZ_JsonObject;
begin
  p := '{"title":"' + EscJson(Title) + '","content":"' + EscJson(Content) +
    '","author":"' + EscJson(Author) + '","tags":"' + EscJson(Tags) +
    '","category":"' + EscJson(Category) + '","summary":"' + EscJson(Summary) +
    '","comment":"' + EscJson(Comment) + '","source":"pascal"';
  if Slug <> '' then
    p := p + ',"slug":"' + EscJson(Slug) + '"';
  p := p + '}';
  raw := CallRawParams(WIKI_API_PUT, TPascalString(p), TimeoutMs);
  root := WIKIParseText(raw);
  try
    Result := WIKIParseSave(root, raw);
  finally
    if root <> nil then
      DisposeObject(root);
  end;
end;

function TWIKIClient.DeletePage(const Slug, Actor: string;
  TimeoutMs: UInt64): TWIKIDeleteResult;
var
  p: string;
  raw: TPascalString;
  root: TZ_JsonObject;
begin
  p := '{"slug":"' + EscJson(Slug) + '","actor":"' + EscJson(Actor) + '"}';
  raw := CallRawParams(WIKI_API_DELETE, TPascalString(p), TimeoutMs);
  root := WIKIParseText(raw);
  try
    Result := WIKIParseDelete(root, raw);
  finally
    if root <> nil then
      DisposeObject(root);
  end;
end;

{ -------------------------------------------------------------- submissions }

function TWIKIClient.Submit(const Title, Content, Source, Author, Summary,
  Category, Tags, Url, DedupeKey, TargetSlug: string; TimeoutMs: UInt64): TWIKISubmission;
var
  p: string;
  raw: TPascalString;
  root: TZ_JsonObject;
begin
  p := '{"title":"' + EscJson(Title) + '","content":"' + EscJson(Content) +
    '","source":"' + EscJson(Source) + '","author":"' + EscJson(Author) +
    '","summary":"' + EscJson(Summary) + '","category":"' + EscJson(Category) +
    '","tags":"' + EscJson(Tags) + '","url":"' + EscJson(Url) +
    '","dedupe_key":"' + EscJson(DedupeKey) + '"';
  if TargetSlug <> '' then
    p := p + ',"target_slug":"' + EscJson(TargetSlug) + '"';
  p := p + '}';
  raw := CallRawParams(WIKI_API_SUBMIT, TPascalString(p), TimeoutMs);
  root := WIKIParseText(raw);
  try
    Result := WIKIParseSubmission(root, raw);
  finally
    if root <> nil then
      DisposeObject(root);
  end;
end;

function TWIKIClient.Ingest(const ItemsJson: TPascalString; const Source, Author,
  Category, Tags: string; TimeoutMs: UInt64): TWIKIIngestResult;
var
  p: string;
  raw: TPascalString;
  root: TZ_JsonObject;
begin
  p := '{"source":"' + EscJson(Source) + '","author":"' + EscJson(Author) +
    '","category":"' + EscJson(Category) + '","tags":"' + EscJson(Tags) +
    '","items":' + ItemsJson.Text + '}';
  raw := CallRawParams(WIKI_API_INGEST, TPascalString(p), TimeoutMs);
  root := WIKIParseText(raw);
  try
    Result := WIKIParseIngest(root, raw);
  finally
    if root <> nil then
      DisposeObject(root);
  end;
end;

function TWIKIClient.Submissions(const Status: string; Limit: Integer;
  TimeoutMs: UInt64): TWIKISubmissionList;
var
  p: string;
  raw: TPascalString;
  root: TZ_JsonObject;
begin
  p := '{"status":"' + EscJson(Status) + '","limit":' + IntToStr(Limit) + '}';
  raw := CallRawParams(WIKI_API_SUBMISSIONS, TPascalString(p), TimeoutMs);
  root := WIKIParseText(raw);
  try
    Result := WIKIParseSubmissionList(root, raw);
  finally
    if root <> nil then
      DisposeObject(root);
  end;
end;

function TWIKIClient.GetSubmission(Id: Integer;
  TimeoutMs: UInt64): TWIKISubmissionDetail;
var
  p: string;
  raw: TPascalString;
  root: TZ_JsonObject;
begin
  p := '{"id":' + IntToStr(Id) + '}';
  raw := CallRawParams(WIKI_API_SUBMISSION, TPascalString(p), TimeoutMs);
  root := WIKIParseText(raw);
  try
    Result := WIKIParseSubmissionDetail(root, raw);
  finally
    if root <> nil then
      DisposeObject(root);
  end;
end;

function TWIKIClient.Review(Id: Integer; const Action, Reviewer, Note: string;
  TimeoutMs: UInt64): TWIKIReviewResult;
var
  p: string;
  raw: TPascalString;
  root: TZ_JsonObject;
begin
  p := '{"id":' + IntToStr(Id) + ',"action":"' + EscJson(Action) +
    '","reviewer":"' + EscJson(Reviewer) + '","note":"' + EscJson(Note) + '"}';
  raw := CallRawParams(WIKI_API_REVIEW, TPascalString(p), TimeoutMs);
  root := WIKIParseText(raw);
  try
    Result := WIKIParseReview(root, raw);
  finally
    if root <> nil then
      DisposeObject(root);
  end;
end;

{ ----------------------------------------------------------- history / diff }

function TWIKIClient.History(const Slug: string;
  TimeoutMs: UInt64): TWIKIHistoryResult;
var
  p: string;
  raw: TPascalString;
  root: TZ_JsonObject;
begin
  p := '{"slug":"' + EscJson(Slug) + '"}';
  raw := CallRawParams(WIKI_API_HISTORY, TPascalString(p), TimeoutMs);
  root := WIKIParseText(raw);
  try
    Result := WIKIParseHistory(root, raw);
  finally
    if root <> nil then
      DisposeObject(root);
  end;
end;

function TWIKIClient.Diff(const Slug: string; FromRev, ToRev: Integer;
  TimeoutMs: UInt64): TWIKIDiffResult;
var
  p: string;
  raw: TPascalString;
  root: TZ_JsonObject;
begin
  p := '{"slug":"' + EscJson(Slug) + '"';
  if FromRev > 0 then
    p := p + ',"from_rev":' + IntToStr(FromRev);
  if ToRev > 0 then
    p := p + ',"to_rev":' + IntToStr(ToRev);
  p := p + '}';
  raw := CallRawParams(WIKI_API_DIFF, TPascalString(p), TimeoutMs);
  root := WIKIParseText(raw);
  try
    Result := WIKIParseDiff(root, raw);
  finally
    if root <> nil then
      DisposeObject(root);
  end;
end;

{ ------------------------------------------------------------- bye / shutdown }

function TWIKIClient.Bye(const Reason: string; TimeoutMs: UInt64): Boolean;
var
  req: TZ_JsonObject;
  raw: TPascalString;
  root: TZ_JsonObject;
begin
  Result := False;
  req := WIKINewObject;
  try
    WIKISetS(req, 'reason', Reason);
    raw := CallRaw(WIKI_API_BYE, req, TimeoutMs);
  finally
    DisposeObject(req);
  end;
  root := WIKIParseText(raw);
  try
    Result := WIKIEnvelopeOk(root);
  finally
    if root <> nil then
      DisposeObject(root);
  end;
end;

function TWIKIClient.Shutdown: Boolean;
var
  req: TZ_JsonObject;
  raw: TPascalString;
  root: TZ_JsonObject;
begin
  Result := False;
  req := WIKINewObject;
  try
    raw := CallRaw(WIKI_API_SHUTDOWN, req, 5000);
  finally
    DisposeObject(req);
  end;
  root := WIKIParseText(raw);
  try
    Result := WIKIEnvelopeOk(root);
  finally
    if root <> nil then
      DisposeObject(root);
  end;
end;

end.