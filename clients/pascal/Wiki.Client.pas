unit Wiki.Client;
{ ============================================================================
  Wiki.Client - Pascal HTTP client for zWiki-LF v0.11 (self-contained core).

  Transport: plain HTTP against the local Wiki service.
    * GET  <endpoint>/api/health       -> ServicePresent / Health
    * POST <endpoint>/mcp              -> JSON-RPC 2.0 tools/call (MCP)
  The same /mcp endpoint is what Z-AgentHub auto-discovers and proxies to
  agents, so the desktop tools and the Hub talk to exactly the same API.
  ============================================================================ }
{$IFDEF FPC}
  {$MODE DELPHI}
{$ENDIF FPC}
{$CODEPAGE UTF8}

interface

uses
  SysUtils, Classes,
  Z.Core, Z.PascalStrings, Z.UPascalStrings, Z.Json,
  Wiki.Types, Wiki.Json;

type
  TWIKIClient = class(TCore_Object)
  private
    FEndpoint: string;
    FServiceApp: string;
    FLastError: TPascalString;
    FLastCode: TPascalString;
    FLastRaw: TPascalString;
    FCallCount: Integer;
    FTimeoutCount: Integer;
    FConnected: Boolean;
    function BaseUrl: string;
    function ProbeHealth(TimeoutMs: Integer; out Body: string): Boolean;
    function PostMcp(const RequestJson: string; TimeoutMs: Integer; out Resp: string): Boolean;
    function RpcCall(const ToolName, ArgsJson: string; TimeoutMs: Integer;
      out Env: TZ_JsonObject): Boolean;
    procedure FailFrom(const Code, Msg: TPascalString);
  public
    constructor Create(const Endpoint: string = WIKI_DEFAULT_ENDPOINT;
      const ServiceApp: string = WIKI_SERVICE_APP_NAME);
    destructor Destroy; override;

    function Connect(SettleMs: Integer = 0): Boolean;
    procedure Sync;
    procedure Disconnect;
    function ServicePresent(TimeoutMs: Integer = 800): Boolean;
    function Ping(TimeoutMs: UInt64 = WIKI_TIMEOUT_INFO_MS): Boolean;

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
      const Comment: string = 'pascal wiki.save_page'; const Slug: string = '';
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
    property LastCode: TPascalString read FLastCode;
    property LastRaw: TPascalString read FLastRaw;
    property CallCount: Integer read FCallCount;
    property TimeoutCount: Integer read FTimeoutCount;
  end;

implementation

uses
  fphttpclient;

function JEsc(const S: string): string;
var
  i: Integer;
  c: Char;
begin
  Result := '"';
  for i := 1 to Length(S) do
    begin
      c := S[i];
      case c of
        '"': Result := Result + '\"';
        '\': Result := Result + '\\';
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
  Result := Result + '"';
end;

function KV(const K: string; const V: string): string;
begin
  Result := JEsc(K) + ':' + JEsc(V);
end;

function KVI(const K: string; V: Int64): string;
begin
  Result := JEsc(K) + ':' + IntToStr(V);
end;

function KVB(const K: string; V: Boolean): string;
begin
  if V then
    Result := JEsc(K) + ':true'
  else
    Result := JEsc(K) + ':false';
end;

function Obj(const Pairs: array of string): string;
var
  i: Integer;
  s: string;
begin
  s := '{';
  for i := 0 to High(Pairs) do
    begin
      if Pairs[i] = '' then
        Continue;
      if s <> '{' then
        s := s + ',';
      s := s + Pairs[i];
    end;
  Result := s + '}';
end;

function TagsToText(data: TZ_JsonObject; const Name: string): TPascalString;
var
  arr: TZ_JsonArray;
  i: Integer;
  s: string;
begin
  s := '';
  arr := WIKIArr(data, Name);
  if arr <> nil then
    for i := 0 to arr.Count - 1 do
      begin
        if i > 0 then
          s := s + ', ';
        s := s + arr.S[i];
      end;
  Result := TPascalString(s);
end;

function StrToIntSafe(const S: string): Integer;
begin
  Result := StrToIntDef(Trim(S), 0);
end;

constructor TWIKIClient.Create(const Endpoint, ServiceApp: string);
var
  e: string;
begin
  inherited Create;
  e := Trim(Endpoint);
  while (Length(e) > 0) and (e[Length(e)] = '/') do
    Delete(e, Length(e), 1);
  if e = '' then
    e := WIKI_DEFAULT_ENDPOINT;
  FEndpoint := e;
  FServiceApp := ServiceApp;
  FLastError := '';
  FLastCode := '';
  FLastRaw := '';
  FCallCount := 0;
  FTimeoutCount := 0;
  FConnected := False;
end;

destructor TWIKIClient.Destroy;
begin
  inherited Destroy;
end;

function TWIKIClient.BaseUrl: string;
begin
  Result := FEndpoint;
end;

procedure TWIKIClient.FailFrom(const Code, Msg: TPascalString);
begin
  FLastCode := Code;
  FLastError := Msg;
end;

function TWIKIClient.ProbeHealth(TimeoutMs: Integer; out Body: string): Boolean;
var
  c: TFPHTTPClient;
  code: Integer;
begin
  Result := False;
  Body := '';
  code := 0;
  c := TFPHTTPClient.Create(nil);
  try
    c.ConnectTimeout := TimeoutMs;
    c.IOTimeout := TimeoutMs;
    try
      Body := string(c.Get(BaseUrl + '/api/health'));
      code := c.ResponseStatusCode;
      Result := (code = 200) and (Pos('"app"', Body) > 0) and
        ((Pos('Wiki', Body) > 0) or (Pos('zwiki', LowerCase(Body)) > 0));
    except
      on e: Exception do
        begin
          Result := False;
          FLastError := e.Message;
        end;
    end;
  finally
    c.Free;
  end;
end;

function TWIKIClient.PostMcp(const RequestJson: string; TimeoutMs: Integer;
  out Resp: string): Boolean;
var
  c: TFPHTTPClient;
  ms: TStringStream;
  code: Integer;
begin
  Result := False;
  Resp := '';
  code := 0;
  c := TFPHTTPClient.Create(nil);
  ms := TStringStream.Create(RequestJson);
  try
    c.ConnectTimeout := TimeoutMs;
    c.IOTimeout := TimeoutMs;
    c.AddHeader('Content-Type', 'application/json; charset=utf-8');
    c.AddHeader('Accept', 'application/json');
    c.RequestBody := ms;
    try
      Resp := string(c.Post(BaseUrl + '/mcp'));
      code := c.ResponseStatusCode;
      if (code = 200) or (code = 202) then
        Result := True
      else
        begin
          FLastCode := TPascalString('HTTP_' + IntToStr(code));
          FLastError := TPascalString('HTTP ' + IntToStr(code) + ': ' + Copy(Resp, 1, 400));
          Result := False;
        end;
    except
      on e: Exception do
        begin
          FLastCode := 'NETWORK';
          FLastError := e.Message;
          Inc(FTimeoutCount);
          Result := False;
        end;
    end;
  finally
    c.RequestBody := nil;
    ms.Free;
    c.Free;
  end;
end;

function TWIKIClient.RpcCall(const ToolName, ArgsJson: string; TimeoutMs: Integer;
  out Env: TZ_JsonObject): Boolean;
var
  req, resp: string;
  root, resObj, errObj: TZ_JsonObject;
  cont: TZ_JsonArray;
  txt: string;
begin
  Result := False;
  Env := nil;
  FLastCode := '';
  FLastError := '';
  Inc(FCallCount);
  req := '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":' +
    JEsc(ToolName) + ',"arguments":' + ArgsJson + '}}';
  if not PostMcp(req, TimeoutMs, resp) then
    Exit(False);
  FLastRaw := TPascalString(resp);
  root := WIKIParseText(TPascalString(resp));
  if root = nil then
    begin
      FailFrom('BAD_RESPONSE', 'invalid JSON from /mcp');
      Exit(False);
    end;
  try
    resObj := WIKIObj(root, 'result');
    if resObj = nil then
      begin
        errObj := WIKIObj(root, 'error');
        if errObj <> nil then
          FailFrom(WIKIGetS(errObj, 'code', 'RPC_ERROR'), WIKIGetS(errObj, 'message', 'JSON-RPC error'))
        else
          FailFrom('BAD_RESPONSE', 'missing result in JSON-RPC response');
        Exit(False);
      end;
    cont := WIKIArr(resObj, 'content');
    if (cont = nil) or (cont.Count = 0) then
      begin
        FailFrom('BAD_RESPONSE', 'empty MCP content');
        Exit(False);
      end;
    txt := cont.O[0].S['text'];
    if Trim(txt) = '' then
      begin
        FailFrom('BAD_RESPONSE', 'empty MCP content text');
        Exit(False);
      end;
    Env := WIKIParseText(TPascalString(txt));
    if Env = nil then
      begin
        FailFrom('BAD_RESPONSE', 'MCP tool envelope is not JSON');
        Exit(False);
      end;
    if not WIKIGetB(Env, 'ok', False) then
      begin
        errObj := WIKIObj(Env, 'error');
        if errObj <> nil then
          FailFrom(WIKIGetS(errObj, 'code', 'ERROR'), WIKIGetS(errObj, 'message', ''))
        else
          FailFrom('ERROR', 'tool returned ok=false');
        Env.Free;
        Env := nil;
        Exit(False);
      end;
    Result := True;
  finally
    root.Free;
  end;
end;

function TWIKIClient.Connect(SettleMs: Integer): Boolean;
var
  body: string;
begin
  if SettleMs > 0 then
    Sleep(SettleMs);
  FConnected := ProbeHealth(1500, body);
  Result := FConnected;
end;

procedure TWIKIClient.Sync;
begin
  FConnected := ServicePresent(800);
end;

procedure TWIKIClient.Disconnect;
begin
  FConnected := False;
end;

function TWIKIClient.ServicePresent(TimeoutMs: Integer): Boolean;
var
  body: string;
begin
  Result := ProbeHealth(TimeoutMs, body);
  FConnected := Result;
end;

function TWIKIClient.Ping(TimeoutMs: UInt64): Boolean;
var
  h: TWIKIHealth;
begin
  h := Health(TimeoutMs);
  Result := h.Ok;
end;

function TWIKIClient.Health(TimeoutMs: UInt64): TWIKIHealth;
var
  body: string;
  root, data: TZ_JsonObject;
  h: TWIKIHealth;
begin
  Result := Default(TWIKIHealth);
  body := '';
  if not ProbeHealth(Integer(TimeoutMs), body) then
    begin
      Result.Ok := False;
      Result.ErrorCode := WIKI_ERROR_NOT_READY;
      Result.ErrorMessage := FLastError;
      Exit;
    end;
  Result.RawJSON := TPascalString(body);
  root := WIKIParseText(TPascalString(body));
  if root = nil then
    Exit;
  try
    data := WIKIObj(root, 'data');
    if data = nil then
      Exit;
    Result.Ok := True;
    Result.Status := WIKIGetS(data, 'status', 'ok');
    Result.DbOk := WIKIGetB(data, 'db_ok', False);
    Result.Pages := WIKIGetI(data, 'pages', 0);
    Result.Revisions := WIKIGetI(data, 'revisions', 0);
    Result.Pending := WIKIGetI(data, 'pending', 0);
    Result.UptimeS := WIKIGetF(data, 'uptime_s', 0);
  finally
    root.Free;
  end;
  h := Result;
  if h.Ok then
    FConnected := True;
end;

function TWIKIClient.Info(TimeoutMs: UInt64): TWIKIServiceInfo;
var
  env, data, stats, health: TZ_JsonObject;
begin
  Result := Default(TWIKIServiceInfo);
  if not RpcCall('wiki_status', '{}', Integer(TimeoutMs), env) then
    begin
      Result.ErrorCode := FLastCode;
      Result.ErrorMessage := FLastError;
      Exit;
    end;
  try
    data := WIKIObj(env, 'data');
    if data = nil then
      Exit;
    Result.Ok := True;
    Result.Service := WIKIGetS(data, 'service', WIKI_SERVICE_NAME);
    Result.Version := WIKIGetS(data, 'version', '');
    Result.App := WIKI_SERVICE_APP_NAME;
    Result.Endpoint := BaseUrl;
    Result.Backend := 'flask+sqlite';
    Result.WebUrl := BaseUrl + '/';
    Result.DbPath := '';
    stats := WIKIObj(data, 'stats');
    if stats <> nil then
      begin
        Result.Pages := WIKIGetI(stats, 'pages', 0);
        Result.Revisions := WIKIGetI(stats, 'revisions', 0);
        Result.Pending := WIKIGetI(stats, 'pending', 0);
        Result.Approved := WIKIGetI(stats, 'approved', 0);
        Result.Rejected := WIKIGetI(stats, 'rejected', 0);
      end;
    health := WIKIObj(data, 'health');
    if health <> nil then
      Result.Clients := 0;
    Result.RawJSON := FLastRaw;
  finally
    env.Free;
  end;
end;

function TWIKIClient.Stats(TimeoutMs: UInt64): TWIKIStatsResult;
var
  env, data, stats: TZ_JsonObject;
begin
  Result := Default(TWIKIStatsResult);
  if not RpcCall('wiki_status', '{}', Integer(TimeoutMs), env) then
    begin
      Result.ErrorCode := FLastCode;
      Result.ErrorMessage := FLastError;
      Exit;
    end;
  try
    data := WIKIObj(env, 'data');
    stats := WIKIObj(data, 'stats');
    if stats = nil then
      Exit;
    Result.Ok := True;
    Result.Pages := WIKIGetI(stats, 'pages', 0);
    Result.Revisions := WIKIGetI(stats, 'revisions', 0);
    Result.Pending := WIKIGetI(stats, 'pending', 0);
    Result.Approved := WIKIGetI(stats, 'approved', 0);
    Result.Rejected := WIKIGetI(stats, 'rejected', 0);
    Result.Activity := WIKIGetI(stats, 'activity', 0);
    Result.RawJSON := FLastRaw;
  finally
    env.Free;
  end;
end;

function TWIKIClient.GetPage(const SlugOrTitle: string; WithHistory: Boolean;
  TimeoutMs: UInt64): TWIKIPage;
var
  env, data: TZ_JsonObject;
  backArr: TZ_JsonArray;
  args: string;
begin
  Result := Default(TWIKIPage);
  args := Obj([KV('slug', SlugOrTitle), KVB('with_history', WithHistory)]);
  if not RpcCall('wiki_get_page', args, Integer(TimeoutMs), env) then
    begin
      Result.Ok := False;
      Result.Found := False;
      Result.ErrorCode := FLastCode;
      Result.ErrorMessage := FLastError;
      Exit;
    end;
  try
    data := WIKIObj(env, 'data');
    if data = nil then
      Exit;
    Result.Ok := True;
    Result.Found := True;
    Result.Slug := WIKIGetS(data, 'slug', '');
    Result.Title := WIKIGetS(data, 'title', '');
    Result.Content := WIKIGetS(data, 'content', '');
    Result.SummaryText := WIKIGetS(data, 'summary', '');
    Result.Category := WIKIGetS(data, 'category', '');
    Result.Tags := TagsToText(data, 'tags');
    Result.Author := WIKIGetS(data, 'author', '');
    Result.Source := WIKIGetS(data, 'source', '');
    Result.Protected_ := WIKIGetB(data, 'protected', False) or (WIKIGetI(data, 'protected', 0) <> 0);
    Result.CurrentRev := WIKIGetI(data, 'current_rev', 0);
    Result.CreatedAt := WIKIGetS(data, 'created_at', '');
    Result.UpdatedAt := WIKIGetS(data, 'updated_at', '');
    Result.Backlinks := 0;
    backArr := WIKIArr(data, 'backlinks');
    if backArr <> nil then
      Result.Backlinks := backArr.Count;
    Result.Excerpt := WIKIGetS(data, 'excerpt', '');
    Result.RawJSON := FLastRaw;
  finally
    env.Free;
  end;
end;

function TWIKIClient.ListPages(Limit: Integer; const Category: string;
  Offset: Integer; TimeoutMs: UInt64): TWIKIPageList;
var
  env, data: TZ_JsonObject;
  args: string;
  arr: TZ_JsonArray;
begin
  Result := Default(TWIKIPageList);
  if Category <> '' then
    args := Obj([KVI('limit', Limit), KVI('offset', Offset), KV('category', Category)])
  else
    args := Obj([KVI('limit', Limit), KVI('offset', Offset)]);
  if not RpcCall('wiki_list_pages', args, Integer(TimeoutMs), env) then
    begin
      Result.ErrorCode := FLastCode;
      Result.ErrorMessage := FLastError;
      Exit;
    end;
  try
    data := WIKIObj(env, 'data');
    if data = nil then
      Exit;
    Result.Ok := True;
    Result.Total := WIKIGetI(data, 'total', 0);
    Result.Limit := WIKIGetI(data, 'limit', Limit);
    Result.Offset := WIKIGetI(data, 'offset', Offset);
    arr := WIKIArr(data, 'pages');
    Result.PagesJson := WIKIJsonArrayText(arr);
    Result.RawJSON := FLastRaw;
  finally
    env.Free;
  end;
end;

function TWIKIClient.Search(const Q: string; Limit: Integer;
  TimeoutMs: UInt64): TWIKISearchResult;
var
  env, data: TZ_JsonObject;
  args: string;
begin
  Result := Default(TWIKISearchResult);
  args := Obj([KV('q', Q), KVI('limit', Limit)]);
  if not RpcCall('wiki_search', args, Integer(TimeoutMs), env) then
    begin
      Result.ErrorCode := FLastCode;
      Result.ErrorMessage := FLastError;
      Exit;
    end;
  try
    data := WIKIObj(env, 'data');
    if data = nil then
      Exit;
    Result.Ok := True;
    Result.Query := WIKIGetS(data, 'query', Q);
    Result.Total := WIKIGetI(data, 'total', 0);
    Result.ResultsJson := WIKIJsonArrayText(WIKIArr(data, 'results'));
    Result.RawJSON := FLastRaw;
  finally
    env.Free;
  end;
end;

function TWIKIClient.PutPage(const Title, Content, Author, Tags, Category,
  Summary, Comment, Slug: string; TimeoutMs: UInt64): TWIKISaveResult;
var
  env, data: TZ_JsonObject;
  args: string;
begin
  Result := Default(TWIKISaveResult);
  args := Obj([
    KV('title', Title), KV('content', Content), KV('author', Author),
    KV('tags', Tags), KV('category', Category), KV('summary', Summary),
    KV('comment', Comment), KV('slug', Slug)]);
  if not RpcCall('wiki_save_page', args, Integer(TimeoutMs), env) then
    begin
      Result.ErrorCode := FLastCode;
      Result.ErrorMessage := FLastError;
      Exit;
    end;
  try
    data := WIKIObj(env, 'data');
    if data = nil then
      Exit;
    Result.Ok := True;
    Result.Slug := WIKIGetS(data, 'slug', '');
    Result.Title := WIKIGetS(data, 'title', Title);
    Result.Rev := WIKIGetI(data, 'rev', 0);
    Result.Created := WIKIGetB(data, 'created', False);
    Result.Changed := WIKIGetB(data, 'changed', False);
    Result.RawJSON := FLastRaw;
  finally
    env.Free;
  end;
end;

function TWIKIClient.DeletePage(const Slug, Actor: string;
  TimeoutMs: UInt64): TWIKIDeleteResult;
var
  env, data: TZ_JsonObject;
  args: string;
begin
  Result := Default(TWIKIDeleteResult);
  args := Obj([KV('slug', Slug), KV('actor', Actor)]);
  if not RpcCall('wiki_delete_page', args, Integer(TimeoutMs), env) then
    begin
      Result.ErrorCode := FLastCode;
      Result.ErrorMessage := FLastError;
      Exit;
    end;
  try
    data := WIKIObj(env, 'data');
    if data = nil then
      Exit;
    Result.Ok := True;
    Result.Slug := WIKIGetS(data, 'slug', Slug);
    Result.Deleted := WIKIGetB(data, 'deleted', False);
    Result.RawJSON := FLastRaw;
  finally
    env.Free;
  end;
end;

function TWIKIClient.Submit(const Title, Content, Source, Author, Summary,
  Category, Tags, Url, DedupeKey, TargetSlug: string;
  TimeoutMs: UInt64): TWIKISubmission;
var
  env, data, sub: TZ_JsonObject;
  args: string;
begin
  Result := Default(TWIKISubmission);
  args := Obj([
    KV('title', Title), KV('content', Content), KV('source', Source),
    KV('author', Author), KV('summary', Summary), KV('category', Category),
    KV('tags', Tags), KV('url', Url), KV('dedupe_key', DedupeKey),
    KV('target_slug', TargetSlug)]);
  if not RpcCall('wiki_submit', args, Integer(TimeoutMs), env) then
    begin
      Result.ErrorCode := FLastCode;
      Result.ErrorMessage := FLastError;
      Exit;
    end;
  try
    data := WIKIObj(env, 'data');
    if data = nil then
      Exit;
    Result.Ok := True;
    Result.Duplicate := WIKIGetB(data, 'duplicate', False);
    sub := WIKIObj(data, 'submission');
    if sub <> nil then
      begin
        Result.Id := WIKIGetI(sub, 'id', 0);
        Result.Status := WIKIGetS(sub, 'status', '');
        Result.Title := WIKIGetS(sub, 'title', Title);
        Result.Source := WIKIGetS(sub, 'source', Source);
        Result.Author := WIKIGetS(sub, 'author', Author);
        Result.TargetSlug := WIKIGetS(sub, 'target_slug', '');
        Result.Summary_ := WIKIGetS(sub, 'summary', '');
        Result.CreatedAt := WIKIGetS(sub, 'created_at', '');
      end;
    Result.RawJSON := FLastRaw;
  finally
    env.Free;
  end;
end;

function TWIKIClient.Ingest(const ItemsJson: TPascalString; const Source, Author,
  Category, Tags: string; TimeoutMs: UInt64): TWIKIIngestResult;
var
  env, data: TZ_JsonObject;
  args: string;
begin
  Result := Default(TWIKIIngestResult);
  args := '{"items":' + Trim(ItemsJson.Text) + ',' +
    KV('source', Source) + ',' + KV('author', Author) + ',' +
    KV('category', Category) + ',' + KV('tags', Tags) + '}';
  if not RpcCall('wiki_ingest', args, Integer(TimeoutMs), env) then
    begin
      Result.ErrorCode := FLastCode;
      Result.ErrorMessage := FLastError;
      Exit;
    end;
  try
    data := WIKIObj(env, 'data');
    if data = nil then
      Exit;
    Result.Ok := True;
    Result.Accepted := WIKIGetI(data, 'accepted', 0);
    Result.Duplicate := WIKIGetI(data, 'duplicate', 0);
    Result.Rejected := WIKIGetI(data, 'rejected', 0);
    Result.ResultJson := TPascalString(data.ToJSONString(False).Text);
    Result.RawJSON := FLastRaw;
  finally
    env.Free;
  end;
end;

function TWIKIClient.Submissions(const Status: string; Limit: Integer;
  TimeoutMs: UInt64): TWIKISubmissionList;
var
  env, data, counts: TZ_JsonObject;
  args: string;
begin
  Result := Default(TWIKISubmissionList);
  args := Obj([KV('status', Status), KVI('limit', Limit)]);
  if not RpcCall('wiki_submissions', args, Integer(TimeoutMs), env) then
    begin
      Result.ErrorCode := FLastCode;
      Result.ErrorMessage := FLastError;
      Exit;
    end;
  try
    data := WIKIObj(env, 'data');
    if data = nil then
      Exit;
    Result.Ok := True;
    counts := WIKIObj(data, 'counts');
    if counts <> nil then
      begin
        Result.Pending := WIKIGetI(counts, 'pending', 0);
        Result.Approved := WIKIGetI(counts, 'approved', 0);
        Result.Rejected := WIKIGetI(counts, 'rejected', 0);
      end;
    Result.SubmissionsJson := WIKIJsonArrayText(WIKIArr(data, 'submissions'));
    Result.RawJSON := FLastRaw;
  finally
    env.Free;
  end;
end;

function TWIKIClient.GetSubmission(Id: Integer;
  TimeoutMs: UInt64): TWIKISubmissionDetail;
var
  env, data: TZ_JsonObject;
  args: string;
begin
  Result := Default(TWIKISubmissionDetail);
  args := Obj([KVI('id', Id)]);
  if not RpcCall('wiki_submission', args, Integer(TimeoutMs), env) then
    begin
      Result.ErrorCode := FLastCode;
      Result.ErrorMessage := FLastError;
      Exit;
    end;
  try
    data := WIKIObj(env, 'data');
    if data = nil then
      Exit;
    Result.Ok := True;
    Result.Id := WIKIGetI(data, 'id', Id);
    Result.Status := WIKIGetS(data, 'status', '');
    Result.Title := WIKIGetS(data, 'title', '');
    Result.Source := WIKIGetS(data, 'source', '');
    Result.Author := WIKIGetS(data, 'author', '');
    Result.Content := WIKIGetS(data, 'content', '');
    Result.Summary_ := WIKIGetS(data, 'summary', '');
    Result.Tags := TagsToText(data, 'tags');
    Result.Url := WIKIGetS(data, 'url', '');
    Result.Category := WIKIGetS(data, 'category', '');
    Result.TargetSlug := WIKIGetS(data, 'target_slug', '');
    Result.CreatedAt := WIKIGetS(data, 'created_at', '');
    Result.RawJSON := FLastRaw;
  finally
    env.Free;
  end;
end;

function TWIKIClient.Review(Id: Integer; const Action, Reviewer, Note: string;
  TimeoutMs: UInt64): TWIKIReviewResult;
var
  env, data: TZ_JsonObject;
  args: string;
begin
  Result := Default(TWIKIReviewResult);
  args := Obj([KVI('id', Id), KV('action', Action), KV('reviewer', Reviewer), KV('note', Note)]);
  if not RpcCall('wiki_review', args, Integer(TimeoutMs), env) then
    begin
      Result.ErrorCode := FLastCode;
      Result.ErrorMessage := FLastError;
      Exit;
    end;
  try
    data := WIKIObj(env, 'data');
    if data = nil then
      Exit;
    Result.Ok := True;
    Result.Id := WIKIGetI(data, 'id', Id);
    Result.Status := WIKIGetS(data, 'status', '');
    Result.Reviewer := WIKIGetS(data, 'reviewer', Reviewer);
    Result.Slug := WIKIGetS(data, 'slug', '');
    Result.Rev := WIKIGetI(data, 'rev', 0);
    Result.Created := WIKIGetB(data, 'created', False);
    Result.RawJSON := FLastRaw;
  finally
    env.Free;
  end;
end;

function TWIKIClient.History(const Slug: string;
  TimeoutMs: UInt64): TWIKIHistoryResult;
var
  env, data: TZ_JsonObject;
  arr: TZ_JsonArray;
  args: string;
begin
  Result := Default(TWIKIHistoryResult);
  args := Obj([KV('slug', Slug)]);
  if not RpcCall('wiki_history', args, Integer(TimeoutMs), env) then
    begin
      Result.ErrorCode := FLastCode;
      Result.ErrorMessage := FLastError;
      Exit;
    end;
  try
    data := WIKIObj(env, 'data');
    if data = nil then
      Exit;
    Result.Ok := True;
    Result.Slug := WIKIGetS(data, 'slug', Slug);
    arr := WIKIArr(data, 'history');
    if arr <> nil then
      Result.Revs := arr.Count;
    Result.HistoryJson := WIKIJsonArrayText(arr);
    Result.RawJSON := FLastRaw;
  finally
    env.Free;
  end;
end;

function TWIKIClient.Diff(const Slug: string; FromRev, ToRev: Integer;
  TimeoutMs: UInt64): TWIKIDiffResult;
var
  env, data: TZ_JsonObject;
  args: string;
begin
  Result := Default(TWIKIDiffResult);
  args := Obj([KV('slug', Slug)]);
  if FromRev > 0 then
    args := Obj([KV('slug', Slug), KVI('from_rev', FromRev)]);
  if ToRev > 0 then
    args := Obj([KV('slug', Slug), KVI('from_rev', FromRev), KVI('to_rev', ToRev)]);
  if not RpcCall('wiki_diff', args, Integer(TimeoutMs), env) then
    begin
      Result.ErrorCode := FLastCode;
      Result.ErrorMessage := FLastError;
      Exit;
    end;
  try
    data := WIKIObj(env, 'data');
    if data = nil then
      Exit;
    Result.Ok := True;
    Result.Slug := WIKIGetS(data, 'slug', Slug);
    Result.Title := WIKIGetS(data, 'title', '');
    Result.FromRev := WIKIGetI(data, 'from_rev', 0);
    Result.ToRev := WIKIGetI(data, 'to_rev', 0);
    Result.Added := WIKIGetI(data, 'added', 0);
    Result.Removed := WIKIGetI(data, 'removed', 0);
    Result.Identical := WIKIGetB(data, 'identical', False);
    Result.DiffText := WIKIGetS(data, 'diff', '');
    Result.RawJSON := FLastRaw;
  finally
    env.Free;
  end;
end;

function TWIKIClient.Bye(const Reason: string; TimeoutMs: UInt64): Boolean;
begin
  FConnected := False;
  Result := True;
end;

function TWIKIClient.Shutdown: Boolean;
begin
  { The slim core service is owned by its launcher / Z-AgentHub; a client
    never kills a shared Wiki service. }
  Result := False;
end;

end.
