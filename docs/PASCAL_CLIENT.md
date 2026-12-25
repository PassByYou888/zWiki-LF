# zWiki-LF Pascal Client

`clients/pascal/` contains the Pascal (Delphi / FPC compatible) client library for the zWiki-LF LingoFuse service (App `Wiki`, endpoint `ipc:wiki`). It follows the same unit layout as zCrawl-LF / zCaption-LF so that Pascal callers can talk to any Z-series LingoFuse service with the same idioms.

## Units

- `Wiki.Types.pas` — constants (`WIKI_DEFAULT_ENDPOINT`, `WIKI_SERVICE_APP_NAME`, `WIKI_API_*`, timeouts), result records, helper methods (`Summary`, `Ok`, `ErrorText`).
- `Wiki.Json.pas` — tiny helpers around `TZ_JsonObject` / `TZ_JsonArray` (`WIKINewObject`, `WIKISetS`, `WIKIGetS`, `WIKIGetI`, `WIKIGetB`, `WIKIArr`, `WIKIJsonBytes`).
- `Wiki.Protocol.pas` — envelope parsing (`WIKIParseText`, `WIKIEnvelopeOk`, `WIKIEnvelopeError`) and parsers for every result record.
- `Wiki.Client.pas` — `TWIKIClient`: LingoFuse transport, connection warm-up, per-API request builders.
- `Wiki.Facade.pas` — `TWIKIFacade`: one-stop facade that probes / attaches / auto-starts the service.
- `Wiki.Service.Manager.pas` — `TWIKIServiceManager`: locate `wiki_lf_service.py`, launch it hidden, probe health, stop it.
- `WikiDemo.Kit.pas` — LCL helpers for the demos: `--name=value` command line switches, `PrintWindow(PW_RENDERFULLCONTENT)` window capture to PNG (no mouse cursor), UTF-8 text writer.
- `lingofuse_import.pas`, `lingofuse_helper.pas` — LingoFuse Pascal bindings (MIT, unmodified).

## Quick start

```pascal
uses Wiki.Types, Wiki.Facade;

var
  F: TWIKIFacade;
  R: TWIKIPage;
  S: TWIKISaveResult;
begin
  F := TWIKIFacade.Create(ExeDir, WIKI_DEFAULT_ENDPOINT, True);
  try
    if not F.EnsureService then
      begin
        WriteLn('service unavailable: ', F.LastMessage);
        Halt(1);
      end;
    R := F.GetPage('首页');
    if R.Ok then
      WriteLn(R.Summary);
    S := F.PutPage('首页', R.Content.Text + #13#10 + '新增一行', 'pascal', '首页, 入门',
      'general', '补充一行', 'wiki.put');
    if S.Ok then
      WriteLn('saved rev ', S.Rev);
  finally
    F.Free;
  end;
end.
```

## Result records

Each call returns a record with `Ok`, `ErrorCode`, `ErrorMessage` and a `Summary` method that formats a one-line status, plus typed fields for the payload. `TZ_JsonObject` fields are returned as `TPascalString` or plain strings, so call `.Text` when an `AnsiString` is expected.

- `TWIKIServiceInfo` — Service, Version, App, Endpoint, Backend, WebUrl, DbPath, Pages, Revisions, Pending, Approved, Rejected, Clients.
- `TWIKIHealth` — Status, DbOk, Pages, Revisions, Pending, UptimeS.
- `TWIKIPage` — Slug, Title, Content, `SummaryText` (page summary field), Category, Tags, Author, Source, Protected_, CurrentRev, CreatedAt, UpdatedAt, Backlinks, Excerpt.
- `TWIKIPageList` — Total, Limit, Offset, `PagesJson` (JSON array text of page summaries).
- `TWIKISearchResult` — Query, Total, `ResultsJson` (JSON array text of hits).
- `TWIKISaveResult` — Slug, Title, Rev, Created, Changed.
- `TWIKISubmission` — Id, Duplicate, Status, Title, Source, Author, TargetSlug, `Summary_` (submission summary field), CreatedAt; `TWIKISubmissionDetail` adds Content, Tags, Url, Category.
- `TWIKISubmissionList` — Pending, Approved, Rejected, `SubmissionsJson` (JSON array text of submission rows).
- `TWIKIReviewResult` — Id, Status, Reviewer, Slug, Rev, Created.
- `TWIKIHistoryResult` — Slug, Revs, `HistoryJson` (array of revisions).
- `TWIKIDiffResult` — Slug, Title, FromRev, ToRev, Added, Removed, Identical, DiffText.
- `TWIKIIngestResult` — Accepted, Duplicate, Rejected, `ResultJson` (full data object JSON including id lists).
- `TWIKIStatsResult` — Pages, Revisions, Pending, Approved, Rejected, Activity.
- `TWIKIDeleteResult` / `TWIKIBoolResult` — Slug/Deleted and Pong/Ok boolean replies.

## TWIKIFacade methods

- `EnsureService` — probe `ipc:wiki`; if nobody answers and `AutoStart` is true, start the Python service from the repository root and wait for `wiki.info`. Returns `True` when the service is ready.
- `ServiceAlive`, `Info`, `Health`, `Stats`.
- `GetPage(SlugOrTitle, WithHistory=False)`, `ListPages(Limit=50, Category='', Offset=0)`, `Search(Q, Limit=20)`.
- `PutPage(Title, Content, Author='pascal', Tags='', Category='general', Summary='', Comment='pascal wiki.put', Slug='')`.
- `DeletePage(Slug, Actor='pascal')`.
- `Submit(Title, Content, Source='pascal-client', Author='pascal-tool', Summary='', Category='general', Tags='', Url='', DedupeKey='')` — queue an external submission for review.
- `Ingest(ItemsJson, Source='pascal-crawler', Author='pascal-crawler', Category='general', Tags='')` — batch submit (JSON array text).
- `Submissions(Status='pending', Limit=100)`, `GetSubmission(Id)`, `Review(Id, Action, Reviewer='pascal-reviewer', Note='')`.
- `History(Slug)`, `Diff(Slug, FromRev=0, ToRev=0)`, `StopService`.

`TWIKIClient` exposes the same calls without auto-start, plus `Connect`, `Ping`, `Bye`, `Shutdown`, `WaitForApi` and raw `CallRaw*` helpers for APIs not yet wrapped.

## Service discovery inside TWIKIServiceManager

1. If `BaseDir` (passed to `TWIKIFacade.Create`) contains `wiki_lf_service.py`, that directory is the repository root.
2. Otherwise the manager walks up from the executable directory (up to six levels) looking for `wiki_lf_service.py`.
3. If not found, the environment variable `WIKI_LF_ROOT` is tried (`<root>/wiki_lf_service.py`).
4. Python interpreter: `WIKI_LF_PYTHON`, then common install locations and virtual environments next to the repository root.
5. The service is launched hidden with `<python> -X utf8 wiki_lf_service.py --config <root>/config/service.json --endpoint ipc:wiki`; stdout/stderr are streamed into `Binary/WIKI_service.log`. If the service was already running the manager simply attaches and leaves it running on exit.

## Transport notes

- All requests are UTF-8 JSON text sent through LingoFuse string-bytes handles (`TDataHandle.WriteStringBytes` / `ReadStringBytes`), with `CallApp('Wiki', ...)` on the `ipc:wiki` endpoint.
- The first calls after connecting retry internally (up to 24 times, 250 ms apart) to absorb the LingoFuse mesh warm-up; once a call succeeds retries stop.
- A process-wide reference-counted mesh is shared by all `TWIKIClient` instances so several clients in one process do not each prepare the transport.
- `TWIKIClient.CallRawParams(Api, ParamsJson)` is available when a caller needs an API that has no typed wrapper yet.