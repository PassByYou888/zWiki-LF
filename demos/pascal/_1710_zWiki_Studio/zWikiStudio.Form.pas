unit zWikiStudio.Form;
{ ============================================================================
  zWikiStudio.Form - LCL GUI demo for the zWiki-LF service (App "Wiki").

  Left: page list with search.  Right: editable Markdown body + summary +
  save button (wiki.put).  The form layout lives in zWikiStudio.Form.lfm
  (component names below match the .lfm 1:1); this unit only wires behaviour.

  --auto mode (for headless evidence):
    _1710_zWiki_Studio.exe --auto --title=首页 --base=<repo>
                           --json=<result.json> --log=<run.log> --shot=<screen.png>
  ============================================================================ }
{$mode delphi}{$H+}
{$CODEPAGE UTF8}

interface

uses
  SysUtils, Classes, Controls, Forms, StdCtrls, ExtCtrls, Graphics, Dialogs, Windows,
  Z.Core, Z.PascalStrings, Z.UPascalStrings, Z.Json,
  Wiki.Types, Wiki.Json, Wiki.Facade, WikiDemo.Kit;

type
  TfrmWikiStudio = class(TForm)
    pnlHeader: TPanel;
    lblTitle: TLabel;
    lblSub: TLabel;
    pnlBody: TPanel;
    pnlLeft: TPanel;
    lblSearch: TLabel;
    edtSearch: TEdit;
    btnSearch: TButton;
    btnRefresh: TButton;
    lstPages: TListBox;
    pnlRight: TPanel;
    lblPageTitle: TLabel;
    lblPageMeta: TLabel;
    memContent: TMemo;
    lblSummary: TLabel;
    edtSummary: TEdit;
    btnSave: TButton;
    lblStatus: TLabel;
    memLog: TMemo;
    tmrAuto: TTimer;
    procedure FormCreate(Sender: TObject);
    procedure FormDestroy(Sender: TObject);
    procedure btnRefreshClick(Sender: TObject);
    procedure btnSearchClick(Sender: TObject);
    procedure lstPagesClick(Sender: TObject);
    procedure btnSaveClick(Sender: TObject);
    procedure tmrAutoTimer(Sender: TObject);
  private
    FFacade: TWIKIFacade;
    FAuto: Boolean;
    FSlugList: TStringList;
    FLog: TStringList;
    FSlug: string;
    FTitle: string;
    FCategory: string;
    FTags: string;
    FRev: Integer;
    FBase: string;
    FJsonPath, FLogPath, FShotPath: string;
    FLastOk: Boolean;
    FLastSummary: string;
    procedure AppendLog(const S: string);
    procedure SetStatus(const S: string);
    procedure FillFromArrayJson(const ArrJson: TPascalString; const EmptyText: string);
    function RefreshList(const SelectSlug: string = ''): Boolean;
    function LoadPage(const SlugOrTitle: string): Boolean;
    function SaveCurrent: Boolean;
    function RunAuto: Boolean;
    procedure SaveEvidence(ok: Boolean);
  end;

var
  frmWikiStudio: TfrmWikiStudio;

implementation

{$R *.lfm}

procedure TfrmWikiStudio.AppendLog(const S: string);
begin
  if memLog <> nil then
    memLog.Lines.Add(S);
  if FLog <> nil then
    begin
      FLog.Add(FormatDateTime('yyyy-mm-dd hh:nn:ss', Now) + ' ' + S);
      if FLogPath <> '' then
        try
          FLog.SaveToFile(FLogPath);
        except
        end;
    end;
end;

procedure TfrmWikiStudio.SetStatus(const S: string);
begin
  if lblStatus <> nil then
    lblStatus.Caption := S;
  lblStatus.Update;
  Application.ProcessMessages;
end;

procedure TfrmWikiStudio.FillFromArrayJson(const ArrJson: TPascalString; const EmptyText: string);
var
  wrap: TZ_JsonObject;
  arr: TZ_JsonArray;
  i: Integer;
  item: TZ_JsonObject;
  s: string;
begin
  lstPages.Items.BeginUpdate;
  try
    lstPages.Items.Clear;
    FSlugList.Clear;
    wrap := TZ_JsonObject.Create;
    try
      if Trim(ArrJson.Text) <> '' then
        wrap.ParseText('{"a":' + ArrJson.Text + '}', True);
      arr := WIKIArr(wrap, 'a');
      if arr <> nil then
        for i := 0 to arr.Count - 1 do
          begin
            item := arr.O[i];
            if item = nil then
              Continue;
            s := item.S['title'];
            if item.Exists('current_rev') then
              s := s + '  ·  r' + IntToStr(item.I['current_rev']);
            lstPages.Items.Add(s);
            FSlugList.Add(item.S['slug']);
          end;
    finally
      wrap.Free;
    end;
    if lstPages.Items.Count = 0 then
      lstPages.Items.Add(EmptyText + '（未找到页面）');
  finally
    lstPages.Items.EndUpdate;
  end;
end;

function TfrmWikiStudio.RefreshList(const SelectSlug: string): Boolean;
var
  r: TWIKIPageList;
  idx: Integer;
begin
  Result := False;
  r := FFacade.ListPages(100);
  if not r.Ok then
    begin
      AppendLog('列表失败：' + r.ErrorCode + ': ' + r.ErrorMessage);
      Exit;
    end;
  FillFromArrayJson(r.PagesJson, '');
  if SelectSlug <> '' then
    begin
      idx := FSlugList.IndexOf(SelectSlug);
      if idx >= 0 then
        lstPages.ItemIndex := idx;
    end;
  AppendLog('页面列表：' + r.Summary);
  Result := True;
end;

function TfrmWikiStudio.LoadPage(const SlugOrTitle: string): Boolean;
var
  r: TWIKIPage;
begin
  Result := False;
  r := FFacade.GetPage(SlugOrTitle);
  if not r.Ok then
    begin
      AppendLog('读取失败：' + r.ErrorCode + ': ' + r.ErrorMessage);
      SetStatus('读取失败：' + r.ErrorMessage);
      Exit;
    end;
  FSlug := r.Slug.Text;
  FTitle := r.Title.Text;
  FCategory := r.Category.Text;
  FTags := r.Tags.Text;
  FRev := r.CurrentRev;
  lblPageTitle.Caption := r.Title.Text;
  lblPageMeta.Caption := '修订 r' + IntToStr(r.CurrentRev) + ' · 作者 ' + r.Author.Text +
    ' · 来源 ' + r.Source.Text + ' · 更新于 ' + r.UpdatedAt.Text +
    ' · 分类 ' + r.Category.Text + ' · 标签 ' + r.Tags.Text;
  memContent.Text := r.Content.Text;
  AppendLog('打开页面：' + r.Summary);
  Result := True;
end;

function TfrmWikiStudio.SaveCurrent: Boolean;
var
  r: TWIKISaveResult;
begin
  Result := False;
  r := FFacade.PutPage(FTitle, memContent.Text, 'zWiki Studio 桌面端', FTags, FCategory,
    Trim(edtSummary.Text), 'studio edit');
  FLastOk := r.Ok;
  if not r.Ok then
    begin
      AppendLog('保存失败：' + r.ErrorCode + ': ' + r.ErrorMessage);
      SetStatus('保存失败：' + r.ErrorMessage);
      Exit;
    end;
  AppendLog('保存：' + r.Summary);
  FLastSummary := r.Summary.Text;
  Result := True;
end;

procedure TfrmWikiStudio.btnRefreshClick(Sender: TObject);
begin
  RefreshList;
  SetStatus('页面列表已刷新');
end;

procedure TfrmWikiStudio.btnSearchClick(Sender: TObject);
var
  q: string;
  r: TWIKISearchResult;
begin
  q := Trim(edtSearch.Text);
  if q = '' then
    begin
      RefreshList;
      Exit;
    end;
  r := FFacade.Search(q, 30);
  if not r.Ok then
    begin
      AppendLog('搜索失败：' + r.ErrorCode + ': ' + r.ErrorMessage);
      Exit;
    end;
  FillFromArrayJson(r.ResultsJson, '“' + q + '”');
  AppendLog(r.Summary);
  SetStatus('搜索结果：' + IntToStr(r.Total) + ' 条');
end;

procedure TfrmWikiStudio.lstPagesClick(Sender: TObject);
begin
  if (lstPages.ItemIndex < 0) or (lstPages.ItemIndex >= FSlugList.Count) then
    Exit;
  if LoadPage(FSlugList[lstPages.ItemIndex]) then
    SetStatus('已打开：' + FTitle + '（r' + IntToStr(FRev) + '）');
end;

procedure TfrmWikiStudio.btnSaveClick(Sender: TObject);
begin
  if FSlug = '' then
    begin
      SetStatus('请先在左侧选择页面');
      Exit;
    end;
  if SaveCurrent then
    begin
      LoadPage(FSlug);
      RefreshList(FSlug);
      SetStatus('已保存：' + FTitle + ' 新修订 r' + IntToStr(FRev));
    end;
end;

procedure TfrmWikiStudio.FormCreate(Sender: TObject);
var
  m: string;
begin
  FAuto := HasCmd('auto');
  FLastOk := False;
  FLastSummary := '';
  FSlug := '';
  FSlugList := TStringList.Create;
  FLog := TStringList.Create;
  FBase := CmdValue('base', '');
  FJsonPath := CmdValue('json', CapSideFile('result.json'));
  FLogPath := CmdValue('log', CapSideFile('run.log'));
  FShotPath := CmdValue('shot', CapSideFile('screen.png'));
  m := CmdValue('q', '');
  if m <> '' then
    edtSearch.Text := m;
  edtSummary.Text := CmdValue('summary', '桌面工作台补充一行修订说明');
  if FBase = '' then
    FBase := ExtractFileDir(ExtractFileDir(ParamStr(0)));
  FFacade := TWIKIFacade.Create(FBase, WIKI_DEFAULT_ENDPOINT, True);
  AppendLog('zWiki-LF Studio 已启动；服务端点 ipc:wiki');
  if FAuto then
    begin
      tmrAuto.Enabled := True;
      SetStatus('自动模式：连接 zWiki-LF…');
    end
  else
    SetStatus('就绪：等待加载页面');
end;

procedure TfrmWikiStudio.FormDestroy(Sender: TObject);
begin
  if FFacade <> nil then
    FFacade.Free;
  if FLog <> nil then
    FLog.Free;
  if FSlugList <> nil then
    FSlugList.Free;
end;

function TfrmWikiStudio.RunAuto: Boolean;
var
  target: string;
  q: string;
  r: TWIKIPage;
begin
  Result := False;
  SetStatus('连接 zWiki-LF 服务…');
  if not FFacade.EnsureService then
    begin
      AppendLog('服务不可用：' + FFacade.LastMessage.Text);
      SetStatus('失败：服务不可用');
      Exit;
    end;
  AppendLog('服务：' + FFacade.Info.Summary);
  if not RefreshList then
    Exit;
  q := Trim(edtSearch.Text);
  if q <> '' then
    begin
      r := FFacade.GetPage(CmdValue('title', '首页'));
      target := CmdValue('title', '首页');
    end
  else
    target := CmdValue('title', '首页');
  if not LoadPage(target) then
    Exit;
  if CmdValue('append', '1') <> '0' then
    memContent.Text := memContent.Text + #13#10 + '> 本行由 zWiki-LF Studio 桌面工作台通过 LingoFuse wiki.put 写入（' +
      FormatDateTime('yyyy-mm-dd hh:nn', Now) + '）。' + #13#10;
  Application.ProcessMessages;
  if not SaveCurrent then
    Exit;
  if not LoadPage(FSlug) then
    Exit;
  RefreshList(FSlug);
  SetStatus('完成：' + FTitle + ' 已保存为 r' + IntToStr(FRev));
  AppendLog('DEMO_OK');
  Result := True;
end;

procedure TfrmWikiStudio.tmrAutoTimer(Sender: TObject);
var
  ok: Boolean;
begin
  tmrAuto.Enabled := False;
  ok := RunAuto;
  Application.ProcessMessages;
  Sleep(400);
  Application.ProcessMessages;
  SaveEvidence(ok);
  Close;
end;

procedure TfrmWikiStudio.SaveEvidence(ok: Boolean);
var
  detail, json: string;
begin
  try
    if CapCaptureForm(Self, FShotPath, detail) then
      AppendLog('截图：' + FShotPath + ' [' + detail + ']')
    else
      AppendLog('截图失败：' + detail);
  except
    on e: Exception do
      AppendLog('截图异常：' + e.Message);
  end;
  json := '{"ok":' + BoolToStr(ok, True) +
    ',"slug":"' + StringReplace(FSlug, '\', '\\', [rfReplaceAll]) + '"' +
    ',"title":"' + StringReplace(FTitle, '"', '\"', [rfReplaceAll]) + '"' +
    ',"rev":' + IntToStr(FRev) +
    ',"summary":"' + StringReplace(FLastSummary, '"', '\"', [rfReplaceAll]) + '"' +
    ',"screenshot":"' + StringReplace(FShotPath, '\', '\\', [rfReplaceAll]) + '"' +
    ',"ts":"' + FormatDateTime('yyyy-mm-dd hh:nn:ss', Now) + '"}';
  CapWriteText(FJsonPath, json);
  try
    FLog.SaveToFile(FLogPath);
  except
  end;
end;

end.
