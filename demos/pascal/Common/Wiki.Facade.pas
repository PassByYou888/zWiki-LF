unit Wiki.Facade;
{ ============================================================================
  Wiki.Facade - the smallest entry point for Pascal callers of zWiki-LF 0.11.

      F := TWIKIFacade.Create(ExeDir, WIKI_DEFAULT_ENDPOINT, True);
      try
        if not F.EnsureService then Halt(1);
        R := F.GetPage('首页');
        if R.Ok then WriteLn(R.Title, ' r', R.CurrentRev);
      finally
        F.Free;
      end;

  Transport is plain HTTP (Wiki.Client): the same /mcp endpoint that
  Z-AgentHub auto-discovers. EnsureService probes GET /api/health and, when
  nothing answers, launches the service shipped next to the desktop exe
  (zWiki.Server.exe) or, in a source checkout, wiki_lf_service.py.
  ============================================================================ }
{$IFDEF FPC}
  {$MODE DELPHI}
{$ENDIF FPC}
{$CODEPAGE UTF8}

interface

uses
  SysUtils, Classes,
  Z.Core, Z.PascalStrings, Z.UPascalStrings,
  Wiki.Types, Wiki.Client;

type
  TWIKIFacade = class(TCore_Object)
  private
    FBaseDir: string;
    FEndpoint: string;
    FAutoStart: Boolean;
    FClient: TWIKIClient;
    FLastMessage: TPascalString;
    FServiceEnsured: Boolean;
    FLaunchedPid: Integer;
    function GetLastMessage: TPascalString;
    function StartLocalService: Boolean;
    function FindServerExe: string;
    function FindServiceScript: string;
  public
    constructor Create(const BaseDir: string = ''; const Endpoint: string = WIKI_DEFAULT_ENDPOINT;
      AutoStart: Boolean = True);
    destructor Destroy; override;

    function EnsureService: Boolean;
    function ServiceAlive: Boolean;
    function Info: TWIKIServiceInfo;
    function Health: TWIKIHealth;
    function Stats: TWIKIStatsResult;
    function GetPage(const SlugOrTitle: string; WithHistory: Boolean = False): TWIKIPage;
    function ListPages(Limit: Integer = 50; const Category: string = ''; Offset: Integer = 0): TWIKIPageList;
    function Search(const Q: string; Limit: Integer = 20): TWIKISearchResult;
    function PutPage(const Title, Content: string; const Author: string = 'pascal';
      const Tags: string = ''; const Category: string = 'general';
      const Summary: string = ''; const Comment: string = 'pascal wiki.save_page';
      const Slug: string = ''): TWIKISaveResult;
    function Submit(const Title, Content: string; const Source: string = 'pascal-client';
      const Author: string = 'pascal-tool'; const Summary: string = '';
      const Category: string = 'general'; const Tags: string = '';
      const Url: string = ''; const DedupeKey: string = ''): TWIKISubmission;
    function Ingest(const ItemsJson: TPascalString; const Source: string = 'pascal-crawler';
      const Author: string = 'pascal-crawler'; const Category: string = 'general';
      const Tags: string = ''): TWIKIIngestResult;
    function Submissions(const Status: string = 'pending'; Limit: Integer = 100): TWIKISubmissionList;
    function GetSubmission(Id: Integer): TWIKISubmissionDetail;
    function Review(Id: Integer; const Action: string;
      const Reviewer: string = 'pascal-reviewer'; const Note: string = ''): TWIKIReviewResult;
    function History(const Slug: string): TWIKIHistoryResult;
    function Diff(const Slug: string; FromRev: Integer = 0; ToRev: Integer = 0): TWIKIDiffResult;
    function DeletePage(const Slug: string; const Actor: string = 'pascal'): TWIKIDeleteResult;
    function StopService: Boolean;

    property Endpoint: string read FEndpoint;
    property Client: TWIKIClient read FClient;
    property LastMessage: TPascalString read GetLastMessage;
  end;

implementation

uses
  Process;

constructor TWIKIFacade.Create(const BaseDir, Endpoint: string; AutoStart: Boolean);
begin
  inherited Create;
  if BaseDir <> '' then
    FBaseDir := BaseDir
  else
    FBaseDir := ExtractFileDir(ParamStr(0));
  FEndpoint := Endpoint;
  FAutoStart := AutoStart;
  FLastMessage := '';
  FServiceEnsured := False;
  FLaunchedPid := 0;
  FClient := TWIKIClient.Create(FEndpoint, WIKI_SERVICE_APP_NAME);
end;

destructor TWIKIFacade.Destroy;
begin
  if FClient <> nil then
    DisposeObject(FClient);
  inherited Destroy;
end;

function TWIKIFacade.GetLastMessage: TPascalString;
begin
  if FLastMessage <> '' then
    Result := FLastMessage
  else if FClient <> nil then
    Result := FClient.LastError
  else
    Result := '';
end;

function TWIKIFacade.ServiceAlive: Boolean;
begin
  Result := (FClient <> nil) and FClient.ServicePresent(1500);
end;

function TWIKIFacade.FindServerExe: string;
var
  exeDir, p: string;
begin
  Result := '';
  exeDir := ExtractFileDir(ParamStr(0));
  p := IncludeTrailingPathDelimiter(exeDir) + 'zWiki.Server.exe';
  if FileExists(p) then
    Exit(p);
  p := IncludeTrailingPathDelimiter(ExtractFileDir(exeDir)) + 'zWiki.Server.exe';
  if FileExists(p) then
    Exit(p);
  p := IncludeTrailingPathDelimiter(FBaseDir) + 'zWiki.Server.exe';
  if FileExists(p) then
    Exit(p);
  p := IncludeTrailingPathDelimiter(FBaseDir) + 'zWiki.Server' + PathDelim + 'zWiki.Server.exe';
  if FileExists(p) then
    Exit(p);
end;

function TWIKIFacade.FindServiceScript: string;
var
  p: string;
begin
  Result := '';
  if FBaseDir = '' then
    Exit;
  p := IncludeTrailingPathDelimiter(FBaseDir) + 'wiki_lf_service.py';
  if FileExists(p) then
    Exit(p);
end;

function TWIKIFacade.StartLocalService: Boolean;
var
  exePath, py, script: string;
  pr: TProcess;
begin
  Result := False;
  exePath := FindServerExe;
  script := FindServiceScript;
  if (exePath = '') and (script = '') then
    begin
      FLastMessage := 'no running Wiki service at ' + FEndpoint +
        ' and no zWiki.Server.exe / wiki_lf_service.py to start';
      Exit;
    end;
  try
    pr := TProcess.Create(nil);
    try
      if exePath <> '' then
        begin
          pr.Executable := exePath;
          pr.CurrentDirectory := ExtractFileDir(exePath);
        end
      else
        begin
          py := GetEnvironmentVariable('WIKI_LF_PYTHON');
          if py = '' then
            py := 'python.exe';
          pr.Executable := py;
          pr.Parameters.Add(script);
        end;
      pr.CurrentDirectory := FBaseDir;
      pr.Options := [poNoConsole];
      pr.Execute;
      FLaunchedPid := pr.ProcessID;
    finally
      pr.Free;
    end;
  except
    on e: Exception do
      begin
        FLastMessage := 'failed to launch Wiki service: ' + e.Message;
        Exit(False);
      end;
  end;
  Result := True;
end;

function TWIKIFacade.EnsureService: Boolean;
var
  i: Integer;
begin
  if FServiceEnsured then
    Exit(True);
  if ServiceAlive then
    begin
      FServiceEnsured := True;
      FLastMessage := TPascalString('zWiki-LF service already running at ' + FEndpoint);
      Exit(True);
    end;
  if not FAutoStart then
    begin
      FLastMessage := TPascalString('zWiki-LF service is not answering at ' + FEndpoint +
        ' (auto-start disabled)');
      Exit(False);
    end;
  if not StartLocalService then
    Exit(False);
  for i := 1 to 60 do
    begin
      Sleep(300);
      if ServiceAlive then
        begin
          FServiceEnsured := True;
          FLastMessage := TPascalString('zWiki-LF service started at ' + FEndpoint);
          Exit(True);
        end;
    end;
  FLastMessage := TPascalString('zWiki-LF service did not answer at ' + FEndpoint +
    ' within 18s after launch');
  Result := False;
end;

function TWIKIFacade.Info: TWIKIServiceInfo;
begin
  if not EnsureService then
    begin
      Result := Default(TWIKIServiceInfo);
      Result.ErrorCode := WIKI_ERROR_NOT_READY;
      Result.ErrorMessage := FLastMessage;
      Exit;
    end;
  Result := FClient.Info(WIKI_TIMEOUT_INFO_MS);
end;

function TWIKIFacade.Health: TWIKIHealth;
begin
  if not EnsureService then
    begin
      Result := Default(TWIKIHealth);
      Result.ErrorCode := WIKI_ERROR_NOT_READY;
      Result.ErrorMessage := FLastMessage;
      Exit;
    end;
  Result := FClient.Health(WIKI_TIMEOUT_INFO_MS);
end;

function TWIKIFacade.Stats: TWIKIStatsResult;
begin
  if not EnsureService then
    begin
      Result := Default(TWIKIStatsResult);
      Result.ErrorCode := WIKI_ERROR_NOT_READY;
      Result.ErrorMessage := FLastMessage;
      Exit;
    end;
  Result := FClient.Stats(WIKI_TIMEOUT_INFO_MS);
end;

function TWIKIFacade.GetPage(const SlugOrTitle: string; WithHistory: Boolean): TWIKIPage;
begin
  if not EnsureService then
    begin
      Result := Default(TWIKIPage);
      Result.ErrorCode := WIKI_ERROR_NOT_READY;
      Result.ErrorMessage := FLastMessage;
      Exit;
    end;
  Result := FClient.GetPage(SlugOrTitle, WithHistory, WIKI_TIMEOUT_CALL_MS);
end;

function TWIKIFacade.ListPages(Limit: Integer; const Category: string; Offset: Integer): TWIKIPageList;
begin
  if not EnsureService then
    begin
      Result := Default(TWIKIPageList);
      Result.ErrorCode := WIKI_ERROR_NOT_READY;
      Result.ErrorMessage := FLastMessage;
      Exit;
    end;
  Result := FClient.ListPages(Limit, Category, Offset, WIKI_TIMEOUT_LIST_MS);
end;

function TWIKIFacade.Search(const Q: string; Limit: Integer): TWIKISearchResult;
begin
  if not EnsureService then
    begin
      Result := Default(TWIKISearchResult);
      Result.ErrorCode := WIKI_ERROR_NOT_READY;
      Result.ErrorMessage := FLastMessage;
      Exit;
    end;
  Result := FClient.Search(Q, Limit, WIKI_TIMEOUT_CALL_MS);
end;

function TWIKIFacade.PutPage(const Title, Content, Author, Tags, Category, Summary,
  Comment, Slug: string): TWIKISaveResult;
begin
  if not EnsureService then
    begin
      Result := Default(TWIKISaveResult);
      Result.ErrorCode := WIKI_ERROR_NOT_READY;
      Result.ErrorMessage := FLastMessage;
      Exit;
    end;
  Result := FClient.PutPage(Title, Content, Author, Tags, Category, Summary, Comment, Slug,
    WIKI_TIMEOUT_CALL_MS);
end;

function TWIKIFacade.Submit(const Title, Content, Source, Author, Summary,
  Category, Tags, Url, DedupeKey: string): TWIKISubmission;
begin
  if not EnsureService then
    begin
      Result := Default(TWIKISubmission);
      Result.ErrorCode := WIKI_ERROR_NOT_READY;
      Result.ErrorMessage := FLastMessage;
      Exit;
    end;
  Result := FClient.Submit(Title, Content, Source, Author, Summary, Category, Tags, Url,
    DedupeKey, '', WIKI_TIMEOUT_SUBMIT_MS);
end;

function TWIKIFacade.Ingest(const ItemsJson: TPascalString; const Source, Author,
  Category, Tags: string): TWIKIIngestResult;
begin
  if not EnsureService then
    begin
      Result := Default(TWIKIIngestResult);
      Result.ErrorCode := WIKI_ERROR_NOT_READY;
      Result.ErrorMessage := FLastMessage;
      Exit;
    end;
  Result := FClient.Ingest(ItemsJson, Source, Author, Category, Tags, WIKI_TIMEOUT_LIST_MS);
end;

function TWIKIFacade.Submissions(const Status: string; Limit: Integer): TWIKISubmissionList;
begin
  if not EnsureService then
    begin
      Result := Default(TWIKISubmissionList);
      Result.ErrorCode := WIKI_ERROR_NOT_READY;
      Result.ErrorMessage := FLastMessage;
      Exit;
    end;
  Result := FClient.Submissions(Status, Limit, WIKI_TIMEOUT_LIST_MS);
end;

function TWIKIFacade.GetSubmission(Id: Integer): TWIKISubmissionDetail;
begin
  if not EnsureService then
    begin
      Result := Default(TWIKISubmissionDetail);
      Result.ErrorCode := WIKI_ERROR_NOT_READY;
      Result.ErrorMessage := FLastMessage;
      Exit;
    end;
  Result := FClient.GetSubmission(Id, WIKI_TIMEOUT_CALL_MS);
end;

function TWIKIFacade.Review(Id: Integer; const Action, Reviewer, Note: string): TWIKIReviewResult;
begin
  if not EnsureService then
    begin
      Result := Default(TWIKIReviewResult);
      Result.ErrorCode := WIKI_ERROR_NOT_READY;
      Result.ErrorMessage := FLastMessage;
      Exit;
    end;
  Result := FClient.Review(Id, Action, Reviewer, Note, WIKI_TIMEOUT_CALL_MS);
end;

function TWIKIFacade.History(const Slug: string): TWIKIHistoryResult;
begin
  if not EnsureService then
    begin
      Result := Default(TWIKIHistoryResult);
      Result.ErrorCode := WIKI_ERROR_NOT_READY;
      Result.ErrorMessage := FLastMessage;
      Exit;
    end;
  Result := FClient.History(Slug, WIKI_TIMEOUT_CALL_MS);
end;

function TWIKIFacade.Diff(const Slug: string; FromRev, ToRev: Integer): TWIKIDiffResult;
begin
  if not EnsureService then
    begin
      Result := Default(TWIKIDiffResult);
      Result.ErrorCode := WIKI_ERROR_NOT_READY;
      Result.ErrorMessage := FLastMessage;
      Exit;
    end;
  Result := FClient.Diff(Slug, FromRev, ToRev, WIKI_TIMEOUT_CALL_MS);
end;

function TWIKIFacade.DeletePage(const Slug, Actor: string): TWIKIDeleteResult;
begin
  if not EnsureService then
    begin
      Result := Default(TWIKIDeleteResult);
      Result.ErrorCode := WIKI_ERROR_NOT_READY;
      Result.ErrorMessage := FLastMessage;
      Exit;
    end;
  Result := FClient.DeletePage(Slug, Actor, WIKI_TIMEOUT_CALL_MS);
end;

function TWIKIFacade.StopService: Boolean;
begin
  Result := False;
  if FLaunchedPid > 0 then
    begin
      try
        with TProcess.Create(nil) do
          try
            Executable := 'taskkill.exe';
            Parameters.Add('/PID');
            Parameters.Add(IntToStr(FLaunchedPid));
            Parameters.Add('/F');
            Options := [poNoConsole, poWaitOnExit];
            Execute;
          finally
            Free;
          end;
        Result := True;
      except
        Result := False;
      end;
      FLaunchedPid := 0;
      FServiceEnsured := False;
    end;
end;

end.
