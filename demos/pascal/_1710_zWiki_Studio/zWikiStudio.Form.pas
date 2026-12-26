unit zWikiStudio.Form;
{ ============================================================================
  zWikiStudio.Form - modern bilingual LCL workbench for zWiki-LF (App "Wiki").

  Layout lives in zWikiStudio.Form.lfm (component names match 1:1); this unit
  only wires behaviour, bilingual captions and the LingoFuse facade calls.

  --auto mode (for headless evidence):
    _1710_zWiki_Studio.exe --auto --title=首页 --base=<repo>
                           --json=<result.json> --log=<run.log> --shot=<screen.png>
  --lang=en|zh-CN selects the UI language (persisted in desktop_ui.ini).
  ============================================================================ }
{$mode delphi}{$H+}
{$CODEPAGE UTF8}

interface

uses
  SysUtils, Classes, Controls, Forms, StdCtrls, Buttons, ExtCtrls, Graphics, Dialogs, Windows,
  Z.Core, Z.PascalStrings, Z.UPascalStrings, Z.Json,
  Wiki.Types, Wiki.Json, Wiki.Facade, WikiDemo.Kit, Wiki.UiKit;

type
  TfrmWikiStudio = class(TForm)
    pnlHeader: TPanel;
    pnlAccent: TPanel;
    pnlBrand: TPanel;
    lblBrand: TLabel;
    lblTitle: TLabel;
    lblSub: TLabel;
    btnLangZh: TButton;
    btnLangEn: TButton;
    pnlHeaderLine: TPanel;
    pnlMain: TPanel;
    pnlSide: TPanel;
    lblSearch: TLabel;
    edtSearch: TEdit;
    btnSearch: TButton;
    btnRefresh: TButton;
    lblCount: TLabel;
    lstPages: TListBox;
    pnlEditor: TPanel;
    lblPageTitle: TLabel;
    lblPageMeta: TLabel;
    pnlEditorLine: TPanel;
    lblContentLabel: TLabel;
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
    procedure btnLangZhClick(Sender: TObject);
    procedure btnLangEnClick(Sender: TObject);
    procedure tmrAutoTimer(Sender: TObject);
  private
    FFacade: TWIKIFacade;
    FAuto: Boolean;
    FLang: string;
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
    function L(const Zh, En: string): string;
    procedure ApplyLanguage;
    procedure SwitchLanguage(const NewLang: string);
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

function TfrmWikiStudio.L(const Zh, En: string): string;
begin
  Result := UiLoc(FLang, Zh, En);
end;

procedure TfrmWikiStudio.ApplyLanguage;
begin
  if FLang = 'en' then
    begin
      Caption := 'zWiki Studio';
      lblSub.Caption := 'zWiki-LF desktop workbench · browse pages · edit online · save revisions';
      lblSearch.Caption := 'Search pages';
      btnSearch.Caption := 'Search';
      btnRefresh.Caption := 'Refresh page list';
      lblContentLabel.Caption := 'Content (Markdown)';
      lblSummary.Caption := 'Change summary';
      btnSave.Caption := 'Save revision (wiki.put)';
      lblStatus.Caption := 'Ready · choose a page to begin';
      lblPageTitle.Caption := '(No page open)';
      lblPageMeta.Caption := 'Revision — · Author — · Source — · Updated —';
      if (Trim(edtSummary.Text) = '') or (edtSummary.Text = '桌面工作台在线编辑') or
         (edtSummary.Text = 'Desktop workbench edit') then
        edtSummary.Text := 'Desktop workbench edit';
    end
  else
    begin
      Caption := 'zWiki Studio';
      lblSub.Caption := 'zWiki-LF 桌面工作台 · 浏览页面 · 在线编辑 · 保存修订（LingoFuse wiki.put）';
      lblSearch.Caption := '搜索页面';
      btnSearch.Caption := '搜索';
      btnRefresh.Caption := '刷新页面列表';
      lblContentLabel.Caption := '正文（Markdown）';
      lblSummary.Caption := '修改摘要';
      btnSave.Caption := '保存为修订（wiki.put）';
      lblStatus.Caption := '就绪：等待加载页面';
      lblPageTitle.Caption := '（未打开页面）';
      lblPageMeta.Caption := '修订 — · 作者 — · 来源 — · 更新时间 —';
      if (Trim(edtSummary.Text) = '') or (edtSummary.Text = '桌面工作台在线编辑') or
         (edtSummary.Text = 'Desktop workbench edit') then
        edtSummary.Text := '桌面工作台在线编辑';
    end;
  if FSlugList.Count > 0 then
    lblCount.Caption := L('页面 · ' + IntToStr(FSlugList.Count) + ' 条',
      'Pages · ' + IntToStr(FSlugList.Count))
  else
    lblCount.Caption := L('页面', 'Pages');
  UiStylePrimary(btnSearch);
  UiStyleSecondary(btnRefresh);
  UiStylePrimary(btnSave);
  UiStyleLang(btnLangZh, FLang <> 'en');
  UiStyleLang(btnLangEn, FLang = 'en');
  pnlAccent.Color := UI_COLOR_ACCENT;
  pnlBrand.Color := UI_COLOR_ACCENT;
  pnlHeader.Color := UI_COLOR_CARD;
  pnlHeaderLine.Color := UI_COLOR_BORDER;
  pnlEditorLine.Color := UI_COLOR_BORDER;
  pnlMain.Color := UI_COLOR_BG;
  pnlSide.Color := UI_COLOR_CARD;
  pnlEditor.Color := UI_COLOR_CARD;
  lblTitle.Font.Color := 2758415;
  lblSub.Font.Color := 9139300;
  lblPageTitle.Font.Color := 2758415;
  lblPageMeta.Font.Color := 9139300;
  lblContentLabel.Font.Color := 2758415;
  lblSummary.Font.Color := 2758415;
  lblStatus.Font.Color := UI_COLOR_ACCENT;
  memLog.Color := UI_COLOR_BG;
end;

procedure TfrmWikiStudio.SwitchLanguage(const NewLang: string);
var
  saved: Boolean;
begin
  if NewLang = FLang then
    Exit;
  FLang := NewLang;
  UiSaveLang('studio', FLang, saved);
  ApplyLanguage;
  if (FSlug <> '') and (FFacade <> nil) then
    LoadPage(FSlug);
  if not FAuto then
    lblStatus.Caption := L('就绪：等待加载页面', 'Ready · choose a page to begin');
end;

procedure TfrmWikiStudio.btnLangZhClick(Sender: TObject);
begin
  SwitchLanguage('zh-CN');
end;

procedure TfrmWikiStudio.btnLangEnClick(Sender: TObject);
begin
  SwitchLanguage('en');
end;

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
      lstPages.Items.Add(EmptyText + L('（未找到页面）', ' (no pages found)'));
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
      AppendLog(L('列表失败：', 'List failed: ') + r.ErrorCode + ': ' + r.ErrorMessage);
      Exit;
    end;
  FillFromArrayJson(r.PagesJson, '');
  lblCount.Caption := L('页面 · ' + IntToStr(FSlugList.Count) + ' 条',
    'Pages · ' + IntToStr(FSlugList.Count));
  if SelectSlug <> '' then
    begin
      idx := FSlugList.IndexOf(SelectSlug);
      if idx >= 0 then
        lstPages.ItemIndex := idx;
    end;
  AppendLog(L('已列出页面：', 'Pages listed: ') + IntToStr(FSlugList.Count));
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
      AppendLog(L('读取失败：', 'Load failed: ') + r.ErrorCode + ': ' + r.ErrorMessage);
      SetStatus(L('读取失败：', 'Load failed: ') + r.ErrorMessage);
      Exit;
    end;
  FSlug := r.Slug.Text;
  FTitle := r.Title.Text;
  FCategory := r.Category.Text;
  FTags := r.Tags.Text;
  FRev := r.CurrentRev;
  lblPageTitle.Caption := r.Title.Text;
  lblPageMeta.Caption :=
    L('修订', 'Revision') + ' r' + IntToStr(r.CurrentRev) + ' · ' +
    L('作者 ', 'Author ') + r.Author.Text + ' · ' +
    L('来源 ', 'Source ') + r.Source.Text + ' · ' +
    L('更新于 ', 'Updated ') + r.UpdatedAt.Text + ' · ' +
    L('分类 ', 'Category ') + r.Category.Text + ' · ' +
    L('标签 ', 'Tags ') + r.Tags.Text;
  memContent.Text := r.Content.Text;
  AppendLog(L('已打开页面：', 'Opened page: ') + r.Slug.Text);
  Result := True;
end;

function TfrmWikiStudio.SaveCurrent: Boolean;
var
  r: TWIKISaveResult;
begin
  Result := False;
  r := FFacade.PutPage(FTitle, memContent.Text, 'zWiki Studio', FTags, FCategory,
    Trim(edtSummary.Text), 'studio edit');
  FLastOk := r.Ok;
  if not r.Ok then
    begin
      AppendLog(L('保存失败：', 'Save failed: ') + r.ErrorCode + ': ' + r.ErrorMessage);
      SetStatus(L('保存失败：', 'Save failed: ') + r.ErrorMessage);
      Exit;
    end;
  AppendLog(L('已保存修订：', 'Revision saved: ') + FSlug);
  FLastSummary := r.Summary.Text;
  Result := True;
end;

procedure TfrmWikiStudio.btnRefreshClick(Sender: TObject);
begin
  if RefreshList then
    SetStatus(L('页面列表已刷新', 'Page list refreshed'));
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
      AppendLog(L('搜索失败：', 'Search failed: ') + r.ErrorCode + ': ' + r.ErrorMessage);
      Exit;
    end;
  FillFromArrayJson(r.ResultsJson, L('“' + q + '”', '"' + q + '"'));
  lblCount.Caption := L('搜索结果 · ' + IntToStr(r.Total) + ' 条',
    'Results · ' + IntToStr(r.Total));
  AppendLog(L('搜索：', 'Search: ') + q + ' → ' + IntToStr(r.Total));
  SetStatus(L('搜索结果：' + IntToStr(r.Total) + ' 条',
    'Search results: ' + IntToStr(r.Total)));
end;

procedure TfrmWikiStudio.lstPagesClick(Sender: TObject);
begin
  if (lstPages.ItemIndex < 0) or (lstPages.ItemIndex >= FSlugList.Count) then
    Exit;
  if LoadPage(FSlugList[lstPages.ItemIndex]) then
    SetStatus(L('已打开：', 'Opened: ') + FTitle + L('（r', ' (r') + IntToStr(FRev) + L('）', ')'));
end;

procedure TfrmWikiStudio.btnSaveClick(Sender: TObject);
begin
  if FSlug = '' then
    begin
      SetStatus(L('请先在左侧选择页面', 'Choose a page on the left first'));
      Exit;
    end;
  if SaveCurrent then
    begin
      LoadPage(FSlug);
      RefreshList(FSlug);
      SetStatus(L('已保存：', 'Saved: ') + FTitle + L(' 新修订 r', ' new revision r') + IntToStr(FRev));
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
  UiLoadLang('studio', FLang);
  FBase := CmdValue('base', '');
  FJsonPath := CmdValue('json', CapSideFile('result.json'));
  FLogPath := CmdValue('log', CapSideFile('run.log'));
  FShotPath := CmdValue('shot', CapSideFile('screen.png'));
  ApplyLanguage;
  m := CmdValue('q', '');
  if m <> '' then
    edtSearch.Text := m;
  edtSummary.Text := CmdValue('summary', L('桌面工作台在线编辑', 'Desktop workbench edit'));
  if FBase = '' then
    FBase := ExtractFileDir(ExtractFileDir(ParamStr(0)));
  FFacade := TWIKIFacade.Create(FBase, WIKI_DEFAULT_ENDPOINT, True);
  AppendLog(L('zWiki Studio 已启动；服务端点 ipc:wiki',
    'zWiki Studio started; service endpoint ipc:wiki'));
  if FAuto then
    begin
      tmrAuto.Enabled := True;
      SetStatus(L('自动模式：连接 zWiki-LF…', 'Auto mode: connecting to zWiki-LF…'));
    end
  else
    SetStatus(L('就绪：等待加载页面', 'Ready · choose a page to begin'));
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
begin
  Result := False;
  SetStatus(L('连接 zWiki-LF 服务…', 'Connecting to zWiki-LF…'));
  if not FFacade.EnsureService then
    begin
      AppendLog(L('服务不可用：', 'Service unavailable: ') + FFacade.LastMessage.Text);
      SetStatus(L('失败：服务不可用', 'Failed: service unavailable'));
      Exit;
    end;
  AppendLog(L('服务已连接：', 'Service connected: ') + WIKI_DEFAULT_ENDPOINT);
  if not RefreshList then
    Exit;
  target := CmdValue('title', L('首页', 'Home'));
  if not LoadPage(target) then
    Exit;
  if CmdValue('append', '1') <> '0' then
    memContent.Text := memContent.Text + #13#10 +
      L('> 本行由 zWiki-LF Studio 桌面工作台通过 LingoFuse wiki.put 写入（',
        '> Appended by zWiki-LF Studio via LingoFuse wiki.put (') +
      FormatDateTime('yyyy-mm-dd hh:nn', Now) + L('）。', ').') + #13#10;
  Application.ProcessMessages;
  if not SaveCurrent then
    Exit;
  if not LoadPage(FSlug) then
    Exit;
  RefreshList(FSlug);
  SetStatus(L('完成：', 'Done: ') + FTitle + L(' 已保存为 r', ' saved as r') + IntToStr(FRev));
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
      AppendLog(L('截图：', 'Screenshot: ') + FShotPath + ' [' + detail + ']')
    else
      AppendLog(L('截图失败：', 'Screenshot failed: ') + detail);
  except
    on e: Exception do
      AppendLog(L('截图异常：', 'Screenshot error: ') + e.Message);
  end;
  json := '{"ok":' + BoolToStr(ok, True) +
    ',"slug":"' + StringReplace(FSlug, '\', '\\', [rfReplaceAll]) + '"' +
    ',"title":"' + StringReplace(FTitle, '"', '\"', [rfReplaceAll]) + '"' +
    ',"rev":' + IntToStr(FRev) +
    ',"lang":"' + FLang + '"' +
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