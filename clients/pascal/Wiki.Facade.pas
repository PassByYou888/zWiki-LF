unit Wiki.Facade;
{ ============================================================================
  Wiki.Facade - the smallest entry point for Pascal callers of zWiki-LF.

      F := TWIKIFacade.Create(ExeDir, WIKI_DEFAULT_ENDPOINT, True);
      try
        if not F.EnsureService then Halt(1);
        R := F.GetPage('首页');
        if R.Ok then WriteLn(R.Title, ' r', R.CurrentRev);
      finally
        F.Free;
      end;

  EnsureService probes the endpoint, attaches to a running service or starts
  wiki_lf_service.py from the repository root (config/service.json).
  ============================================================================ }
{$IFDEF FPC}
  {$MODE DELPHI}
{$ENDIF FPC}

interface

uses
  SysUtils, Classes,
  Z.Core, Z.PascalStrings, Z.UPascalStrings,
  Wiki.Types, Wiki.Json, Wiki.Protocol, Wiki.Client, Wiki.Service.Manager;

type
  TWIKIFacade = class(TCore_Object)
  private
    FBaseDir: string;
    FEndpoint: string;
    FAutoStart: Boolean;
    FClient: TWIKIClient;
    FManager: TWIKIServiceManager;
    FLastMessage: TPascalString;
    FServiceEnsured: Boolean;
    function GetLastMessage: TPascalString;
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
      const Summary: string = ''; const Comment: string = 'pascal wiki.put';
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
    property Manager: TWIKIServiceManager read FManager;
    property LastMessage: TPascalString read GetLastMessage;
  end;

implementation

constructor TWIKIFacade.Create(const BaseDir, Endpoint: string; AutoStart: Boolean);
begin
  inherited Create;
  if BaseDir <> '' then
    FBaseDir := BaseDir
  else
    FBaseDir := WIKIExeDir;
  FEndpoint := Endpoint;
  FAutoStart := AutoStart;
  FLastMessage := '';
  FServiceEnsured := False;
  FClient := TWIKIClient.Create(FEndpoint, WIKI_SERVICE_APP_NAME);
  FManager := nil;
end;

destructor TWIKIFacade.Destroy;
begin
  if FClient <> nil then
    DisposeObject(FClient);
  if FManager <> nil then
    DisposeObject(FManager);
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

function TWIKIFacade.EnsureService: Boolean;
var
  cfg: TWIKIServiceConfig;
  msg: TPascalString;
begin
  if FServiceEnsured then
    Exit(True);
  if ServiceAlive then
    begin
      FServiceEnsured := True;
      FLastMessage := 'zWiki-LF service already running at ' + FEndpoint;
      Exit(True);
    end;
  if not FAutoStart then
    begin
      FLastMessage := 'zWiki-LF service is not answering at ' + FEndpoint + ' (auto-start disabled)';
      Exit(False);
    end;
  cfg := WIKIDefaultServiceConfig(FBaseDir, FEndpoint, '');
  FManager := TWIKIServiceManager.Create(cfg);
  if not FManager.EnsureRunning(msg) then
    begin
      FLastMessage := msg;
      Exit(False);
    end;
  FLastMessage := msg;
  FServiceEnsured := True;
  Result := True;
end;

function TWIKIFacade.Info: TWIKIServiceInfo;
begin
  if not EnsureService then
    begin
      Result := Default(TWIKIServiceInfo);
      Result.Ok := False;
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
      Result.Ok := False;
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
      Result.Ok := False;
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
      Result.Ok := False;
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
      Result.Ok := False;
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
      Result.Ok := False;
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
      Result.Ok := False;
      Result.ErrorCode := WIKI_ERROR_NOT_READY;
      Result.ErrorMessage := FLastMessage;
      Exit;
    end;
  Result := FClient.PutPage(Title, Content, Author, Tags, Category, Summary, Comment, Slug, WIKI_TIMEOUT_CALL_MS);
end;

function TWIKIFacade.Submit(const Title, Content, Source, Author, Summary,
  Category, Tags, Url, DedupeKey: string): TWIKISubmission;
begin
  if not EnsureService then
    begin
      Result := Default(TWIKISubmission);
      Result.Ok := False;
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
      Result.Ok := False;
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
      Result.Ok := False;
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
      Result.Ok := False;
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
      Result.Ok := False;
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
      Result.Ok := False;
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
      Result.Ok := False;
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
      Result.Ok := False;
      Result.ErrorCode := WIKI_ERROR_NOT_READY;
      Result.ErrorMessage := FLastMessage;
      Exit;
    end;
  Result := FClient.DeletePage(Slug, Actor, WIKI_TIMEOUT_CALL_MS);
end;

function TWIKIFacade.StopService: Boolean;
begin
  Result := False;
  if FManager <> nil then
    Result := FManager.StopService(15000)
  else if FClient <> nil then
    Result := FClient.Shutdown;
end;

end.