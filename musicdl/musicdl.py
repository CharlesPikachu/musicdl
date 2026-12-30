'''
Function:
    Implementation of MusicClient
Author:
    Zhenchao Jin
WeChat Official Account (微信公众号):
    Charles的皮卡丘
'''
import sys
import copy
import click
import json_repair
from threading import Lock
from itertools import chain
from contextlib import suppress
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from rich.progress import Progress, TextColumn, BarColumn, TimeRemainingColumn, MofNCompleteColumn
if __name__ == '__main__':
    from __init__ import __version__
    from modules import BuildMusicClient, LoggerHandle, MusicClientBuilder, SongInfo, BaseMusicClient, smarttrunctable, colorize, printfullline, cursorpickintable, dedupkeeporder, groupandsortsongs
else:
    from .__init__ import __version__
    from .modules import BuildMusicClient, LoggerHandle, MusicClientBuilder, SongInfo, BaseMusicClient, smarttrunctable, colorize, printfullline, cursorpickintable, dedupkeeporder, groupandsortsongs


'''settings'''
BASIC_INFO = '''Function: Music Downloader v%s
Author: Zhenchao Jin
WeChat Official Account (微信公众号): Charles_pikachu (Charles的皮卡丘)
Instructions:
    Enter r: reinitialize the program (i.e., return to the main menu)
    Enter q: exit the program
    Select songs to download:
        Use ↑/↓ to move the cursor within the table
        Press <space> to toggle selection
        Press a to select all, i to invert selection
        Press <enter> to confirm and start downloading
        Press Esc or q to cancel selection
Music Files Save Path:
    %s (root dir is the current directory if using relative path).'''
DEFAULT_MUSIC_SOURCES = ['MiguMusicClient', 'NeteaseMusicClient', 'QQMusicClient', 'KuwoMusicClient', 'QianqianMusicClient']


'''MusicClient'''
class MusicClient():
    LOSSLESS_QUALITY_DEFINITIONS = {'flac', 'wav', 'alac', 'ape', 'wv', 'tta', 'dsf', 'dff'}
    def __init__(self, music_sources: list = [], init_music_clients_cfg: dict = {}, clients_threadings: dict = {}, requests_overrides: dict = {}, search_rules: dict = {}, sort_by: str = 'smart', group_duplicates: bool = True, source_weights: dict = None):
        # prepare and assert
        music_sources = [music_sources] if isinstance(music_sources, str) else music_sources
        assert isinstance(music_sources, Iterable) and isinstance(init_music_clients_cfg, dict) and isinstance(clients_threadings, dict) and isinstance(requests_overrides, dict) and isinstance(search_rules, dict)
        music_sources, init_music_clients_cfg, clients_threadings, requests_overrides, search_rules = copy.deepcopy(music_sources), copy.deepcopy(init_music_clients_cfg), copy.deepcopy(clients_threadings), copy.deepcopy(requests_overrides), copy.deepcopy(search_rules)
        # set attributes
        self.work_dirs = {}
        self.search_rules = search_rules
        self.clients_threadings = clients_threadings
        self.requests_overrides = requests_overrides
        self.music_sources = dedupkeeporder(music_sources if music_sources else DEFAULT_MUSIC_SOURCES)
        self.sort_by = sort_by
        self.group_duplicates = group_duplicates
        self.source_weights = copy.deepcopy(source_weights) if source_weights else None
        self._last_keyword = ''
        # init
        self.logger_handle = LoggerHandle(); self.music_clients: dict[str, BaseMusicClient] = dict()
        for music_source in self.music_sources:
            if music_source not in MusicClientBuilder.REGISTERED_MODULES.keys(): continue
            init_music_client_cfg = {
                'search_size_per_source': 5, 'auto_set_proxies': False, 'random_update_ua': False, 'max_retries': 3, 'maintain_session': False, 'logger_handle': self.logger_handle, 'disable_print': True, 'work_dir': 'musicdl_outputs', 'default_search_cookies': {}, 'default_download_cookies': {}, 
                'default_parse_cookies': {}, 'type': music_source, 'search_size_per_page': 10, 'strict_limit_search_size_per_page': True, 'quark_parser_config': {}, 'freeproxy_settings': None, 'enable_download_curl_cffi': False, 'enable_parse_curl_cffi': False, 'enable_search_curl_cffi': False,
            }
            if music_source in {'GDStudioMusicClient', 'XimalayaMusicClient', 'LizhiMusicClient', 'QingtingMusicClient', 'LRTSMusicClient'}: init_music_client_cfg['search_size_per_source'] = 3
            init_music_client_cfg.update(init_music_clients_cfg.get(music_source, {}))
            self.music_clients[music_source] = BuildMusicClient(module_cfg=init_music_client_cfg)
            self.work_dirs[music_source] = init_music_client_cfg['work_dir']
            if music_source not in self.clients_threadings: self.clients_threadings[music_source] = 5 if music_source not in {'GDStudioMusicClient'} else 10
            if music_source not in self.requests_overrides: self.requests_overrides[music_source] = {}
            if music_source not in self.search_rules: self.search_rules[music_source] = {}
        assert self.music_clients, f'Invalid "music_sources", elements in "music_sources" should be in ({", ".join(MusicClientBuilder.REGISTERED_MODULES.keys())})'
    '''printbasicinfo'''
    def printbasicinfo(self):
        printfullline(ch='-')
        print(BASIC_INFO % (__version__, ', '.join([f'"{v} for {k}"' for k, v in self.work_dirs.items()])))
        printfullline(ch='-')
    '''sort_search_results'''
    def sort_search_results(self, search_results: dict[str, list[SongInfo]], keyword: str = None, sort_by: str = None, group_duplicates: bool = None) -> list[tuple[SongInfo, bool]]:
        return groupandsortsongs(
            search_results=search_results,
            keyword=self._last_keyword if keyword is None else keyword,
            sort_by=self.sort_by if sort_by is None else sort_by,
            group_duplicates=self.group_duplicates if group_duplicates is None else group_duplicates,
            source_weights=self.source_weights,
        )
    '''printandselectsearchresults'''
    def printandselectsearchresults(self, search_results: dict[str, list[SongInfo]], keyword: str = None, sort_by: str = None, group_duplicates: bool = None) -> list[SongInfo]:
        print_titles, print_items, song_infos, row_ids, song_info_pointer = ['ID', 'Singers', 'Songname', 'Filesize', 'Duration', 'Album', 'Source'], [], {}, [], 0
        ordered_results = self.sort_search_results(search_results=search_results, keyword=keyword, sort_by=sort_by, group_duplicates=group_duplicates)
        for search_result, is_folded in ordered_results:
            song_info_pointer += 1; song_infos[str(song_info_pointer)] = search_result; row_ids.append(str(song_info_pointer))
            song_name_display = f"  ↳ {search_result.song_name}" if is_folded else str(search_result.song_name)
            print_items.append([
                colorize(str(song_info_pointer), 'number'), colorize(str(search_result.singers)[:12] + '...' if len(str(search_result.singers)) > 15 else str(search_result.singers), 'singer'), song_name_display, 
                str(search_result.file_size) if search_result.ext not in MusicClient.LOSSLESS_QUALITY_DEFINITIONS else colorize(str(search_result.file_size), 'flac'), str(search_result.duration), str(search_result.album),
                colorize('|'.join([str(s).upper() for s in [str(search_result.source).removesuffix('MusicClient'), search_result.root_source] if s]), 'highlight'),
            ])
        if not print_items: self.logger_handle.warning('No songs found from %s' % ', '.join(self.music_sources)); return []
        print(smarttrunctable(headers=print_titles, rows=print_items, no_trunc_cols=[0, 1, 3, 4, 6]))
        picked_ids = cursorpickintable(print_titles, print_items, row_ids, no_trunc_cols=[0, 1, 3, 4, 6])
        selected_rows = [id2row[i] for i in picked_ids if i in (id2row := dict(zip(row_ids, print_items)))]
        print("\nNo songs selected.\n") if not selected_rows else (print("\nSelected songs:\n"), print(smarttrunctable(headers=print_titles, rows=selected_rows, no_trunc_cols=[0, 1, 3, 4, 6])))
        return [song_infos[i] for i in picked_ids if i in song_infos]
    '''startcmdui'''
    def startcmdui(self):
        while True:
            self.printbasicinfo(); search_results = self.search(keyword=self.processinputs('Please enter keywords to search for songs: '))
            selected_song_infos, final_selected_song_infos = self.printandselectsearchresults(search_results=search_results), []
            for song_info in selected_song_infos:
                final_selected_song_infos.extend(self.printandselectsearchresults({song_info.source: song_info.episodes})) if song_info.episodes else final_selected_song_infos.append(song_info)
            self.download(final_selected_song_infos)
    '''search'''
    def search(self, keyword) -> dict[str, list[SongInfo]]:
        self._last_keyword = keyword
        self.logger_handle.info(f'Searching {colorize(keyword, "highlight")} From {colorize("|".join(self.music_sources), "highlight")}')
        max_workers, main_progress_lock = min(len(self.music_sources), 10), Lock()
        with Progress(TextColumn("{task.description}"), BarColumn(bar_width=None), MofNCompleteColumn(), TimeRemainingColumn(), refresh_per_second=10) as main_process_context:
            main_progress_id = main_process_context.add_task(f"Search From Sources >>> Completed (0/0) Search URLs", total=0)
            def search_func(ms):
                try: return ms, self.music_clients[ms].search(keyword=keyword, num_threadings=self.clients_threadings[ms], request_overrides=self.requests_overrides[ms], rule=self.search_rules[ms], main_process_context=main_process_context, main_progress_id=main_progress_id, main_progress_lock=main_progress_lock)
                except Exception as err: self.logger_handle.error(f'MusicClient.{ms}.search >>> {keyword} (Error: {err})'); return ms, []
            with ThreadPoolExecutor(max_workers=max_workers) as ex: return dict(ex.map(search_func, self.music_sources))
    '''download'''
    def download(self, song_infos: list[dict[SongInfo]] | dict[str, list[SongInfo]]) -> list[SongInfo]:
        classified_song_infos: dict[str, list[SongInfo]] = {}; downloaded_song_infos: list[SongInfo] = []
        song_infos: list[SongInfo] = song_infos if isinstance(song_infos, list) else list(chain.from_iterable(song_infos.values()))
        for song_info in song_infos: classified_song_infos.setdefault(song_info.source, []).append(song_info)
        for source, source_song_infos in classified_song_infos.items():
            downloaded_song_infos.extend(self.music_clients[source].download(song_infos=source_song_infos, num_threadings=self.clients_threadings[source], request_overrides=self.requests_overrides[source]))
        return downloaded_song_infos
    '''parseplaylist'''
    def parseplaylist(self, playlist_url: str) -> list[SongInfo]:
        song_infos: list[SongInfo] = []
        for source in list(self.music_clients.keys()):
            with suppress(Exception): song_infos = self.music_clients[source].parseplaylist(playlist_url, request_overrides=self.requests_overrides[source])
            if len(song_infos := song_infos or []) > 0: break
        return (song_infos or [])
    '''processinputs'''
    def processinputs(self, input_tip='', prefix: str = '\n'):
        # accept user inputs
        user_input = input(prefix + input_tip)
        # quit
        if user_input.lower() == 'q': self.logger_handle.info('Goodbye — thanks for using musicdl; come back anytime!'); sys.exit()
        # restart
        elif user_input.lower() == 'r': self.startcmdui()
        # common inputs
        else: return user_input
    '''str'''
    def __str__(self):
        return 'Welcome to use musicdl!\nYou can visit https://github.com/CharlesPikachu/musicdl for more details.'


'''MusicClientCMD'''
@click.command()
@click.version_option()
@click.option('-k', '--keyword', default=None, help='The keywords for the music search. If left empty, an interactive terminal will open automatically.', type=str, show_default=True)
@click.option('-p', '--playlist-url', '--playlist_url', default=None, help='Given a playlist URL, e.g., "https://music.163.com/#/playlist?id=7583298906", musicdl automatically parses the playlist and downloads all tracks in it.', type=str, show_default=True)
@click.option('-m', '--music-sources', '--music_sources', default=','.join(DEFAULT_MUSIC_SOURCES), help='The music search and download sources.', type=str, show_default=True)
@click.option('-i', '--init-music-clients-cfg', '--init_music_clients_cfg', default=None, help='Config such as `work_dir` for each music client as a JSON string.', type=str, show_default=True)
@click.option('-r', '--requests-overrides', '--requests_overrides', default=None, help='Requests.get / Requests.post kwargs such as `headers` and `proxies` for each music client as a JSON string.', type=str, show_default=True)
@click.option('-c', '--clients-threadings', '--clients_threadings', default=None, help='Number of threads used for each music client as a JSON string.', type=str, show_default=True)
@click.option('-s', '--search-rules', '--search_rules', default=None, help='Search rules for each music client as a JSON string.', type=str, show_default=True)
@click.option('--sort-by', '--sort_by', default='smart', type=click.Choice(['smart', 'quality', 'source', 'none'], case_sensitive=False), help='How to sort aggregated search results.', show_default=True)
@click.option('--group-duplicates/--no-group-duplicates', default=True, help='Whether to group cross-source duplicate songs together.', show_default=True)
def MusicClientCMD(keyword: str, playlist_url: str, music_sources: str, init_music_clients_cfg: str, requests_overrides: str, clients_threadings: str, search_rules: str, sort_by: str, group_duplicates: bool):
    # parse playlist url
    assert keyword is None or playlist_url is None, '"playlist_url" and "keyword" could not be set simultaneously'
    # load json string
    safe_load_func = lambda s: (json_repair.loads(s) or {}) if s else {}
    init_music_clients_cfg = safe_load_func(init_music_clients_cfg); requests_overrides = safe_load_func(requests_overrides)
    clients_threadings = safe_load_func(clients_threadings); search_rules = safe_load_func(search_rules)
    # instance music client
    music_sources = [ms.strip() for ms in music_sources.replace(' ', '').split(',') if ms.strip()]
    music_client = MusicClient(music_sources=music_sources, init_music_clients_cfg=init_music_clients_cfg, clients_threadings=clients_threadings, requests_overrides=requests_overrides, search_rules=search_rules, sort_by=sort_by, group_duplicates=group_duplicates)
    # switch according to keyword and playlist_url
    if (keyword is None) and (playlist_url is None): music_client.startcmdui()
    elif playlist_url is not None: print(music_client); music_client.download(song_infos=music_client.parseplaylist(playlist_url))
    else:
        print(music_client); selected_song_infos, final_selected_song_infos = music_client.printandselectsearchresults(search_results=music_client.search(keyword=keyword)), []
        for song_info in selected_song_infos:
            if song_info.episodes: final_selected_song_infos.extend(music_client.printandselectsearchresults({song_info.source: song_info.episodes}))
            else: final_selected_song_infos.append(song_info)
        music_client.download(song_infos=final_selected_song_infos)


'''tests'''
if __name__ == '__main__':
    music_client = MusicClient()
    music_client.startcmdui()