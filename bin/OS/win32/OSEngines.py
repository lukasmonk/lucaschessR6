import FasterCode

from Code.Z import Util
from Code.Base.Constantes import ENG_INTERNAL
from Code.Engines import Engines


def read_engines(folder_engines):
    dic_engines = {}

    def mas(
        alias, autor, version, url, exe, elo, folder=None, emulate_movetime=None, nodes_compatible=None
    ) -> Engines.Engine:
        if folder is None:
            folder = alias
        path_exe = Util.opj(folder_engines, folder, exe)

        engine = Engines.Engine(alias.lower(), autor, version, url, path_exe)

        engine.set_type(ENG_INTERNAL)
        engine.elo = elo
        engine.set_uci_option("Log", "false")
        engine.set_uci_option("Ponder", "false")
        engine.set_uci_option("Hash", "16")
        engine.set_uci_option("Threads", "1")
        dic_engines[alias] = engine
        if emulate_movetime is not None:
            engine.emulate_movetime = emulate_movetime
        if nodes_compatible is not None:
            engine.set_nodes_compatible(nodes_compatible)
        return engine

    # mas("alouette", "Roland Chastain", "0.1.7", "https://codeberg.org/rchastain/alouette", "alouette32.exe", 800)

    # mas("acqua", "Giovanni Di Maria", "2.0", "https://www.elektrosoft.it/scacchi/acqua/acqua.asp", "acqua.exe", 844)
    mas("eguzkilore", "Lucas Monge", "1.0", "", "eguzkilore.exe", 1000)
    mas("eguzki", "Lucas Monge", "1.0", "", "eguzki.exe", 1500)

    mas(
        "tarrasch",
        "Bill Forster",
        "ToyEngine Beta V0.906",
        "https://www.triplehappy.com/",
        "TarraschToyEngineV0.906.exe",
        1481,
        emulate_movetime=True,
    )

    mas(
        "rocinante",
        "Antonio Torrecillas",
        "2.0",
        "https://sites.google.com/site/barajandotrebejos/",
        "Windows/Intel/rocinante-20-32-ja.exe",
        1800,
    )

    mas("roce", "Roman Hartmann", "0.0390", "https://www.rocechess.ch/rocee.html", "roce39.exe", 1854)

    cm = mas(
        "cinnamon",
        "Giuseppe Cannella",
        "1.2c",
        "https://github.com/gekomad/Cinnamon",
        "cinnamon_1.2c-generic.exe",
        1930,
    )
    cm.set_uci_option("Hash", "32")
    cm.set_min_fixed_depth(2)

    mas("bikjump", "Aart J.C. Bik", "2.01 (32-bit)", "https://www.aartbik.com/strategy.php", "bikjump.exe", 2061)

    cm = mas(
        "clarabit",
        "Salvador Pallares Bejarano",
        "1.00",
        "https://sapabe.googlepages.com",
        "clarabit_100_x32_win.exe",
        2058,
        nodes_compatible=True,
    )
    cm.set_uci_option("OwnBook", "false")

    mas("lime", "Richard Allbert", "v 66", "https://www.geocities.com/taciturn_lemon", "Lime_v66.exe", 2131)

    cm = mas(
        "chispa",
        "Federico Corigliano",
        "4.0.3",
        "https://chispachess.blogspot.com/",
        "chispa403-blend.exe",
        2227,
        nodes_compatible=True,
    )
    cm.set_uci_option("Hash", "32")

    mas("ct800", "Rasmus Althoff", "1.46", "https://www.ct800.net/", "CT800_V1.46_x64.exe", 2720, nodes_compatible=True)

    cm = mas("gaia", "Jean-Francois Romang, David Rabel", "3.5", "https://gaiachess.free.fr", "gaia32.exe", 2378)
    cm.name = "Gaïa 3.5"

    mas(
        "simplex",
        "Antonio Torrecillas",
        "0.9.8",
        "https://sites.google.com/site/barajandotrebejos/",
        "Windows/simplex-098-32-ja.exe",
        2396,
    )

    cm = mas("pawny", "Mincho Georgiev", "0.3.1", "https://pawny.netii.net/", "windows/pawny_0.3.1_x86.exe", 2484)
    cm.set_uci_option("OwnBook", "false")

    mas("umko", "Borko Boskovic", "0.7", "https://umko.sourceforge.net/", "w32/umko_x32.exe", 2488)

    mas(
        "garbochess",
        "Gary Linscott",
        "2.20",
        "https://forwardcoding.com/projects/chess/chess.html",
        "GarboChess2-32.exe",
        2526,
    )

    mas("ufim", "Niyas Khasanov", "8.02", "https://wbec-ridderkerk.nl/html/details1/Ufim.html", "ufim802.exe", 2532)

    cm = mas(
        "alaric",
        "Peter Fendrich",
        "707",
        "https://alaric.fendrich.se/index.html",
        "alaric707.exe",
        2662,
        nodes_compatible=True,
    )
    cm.set_uci_option("BookFile", "")
    cm.remove_log("Alaric.log")
    cm.remove_log("learn.bin")

    mas(
        "cyrano",
        "Harald Johnsen",
        "06B17",
        "https://sites.estvideo.net/tipunch/cyrano/",
        "cyrano.exe",
        2647,
        emulate_movetime=True,
    )

    cm = mas(
        "daydreamer",
        "Aaron Becker",
        "1.75 JA",
        "https://github.com/AaronBecker/daydreamer",
        "windows/32 bit/daydreamer-175-32-ja.exe",
        2670,
        nodes_compatible=True,
    )
    cm.set_min_fixed_depth(2)

    cm = mas(
        "rhetoric",
        "Alberto Sanjuan",
        "1.4.3",
        "https://www.chessrhetoric.com/",
        "Rhetoric_x32.exe",
        2810,
        nodes_compatible=True,
    )
    cm.set_multipv(1, 4)

    cm = mas("cheng", "Martin Sedlák", "4.41", "https://www.vlasak.biz/cheng", "cheng4_x64.exe", 3030)
    cm.set_multipv(10, 256)

    cm = mas(
        "glaurung",
        "Tord RomsTad",
        "2.2 JA",
        "https://www.glaurungchess.com/",
        "windows/glaurung-w64.exe",
        2793,
        nodes_compatible=True,
    )
    cm.set_multipv(10, 500)

    cm = mas("fruit", "Fabien Letouzey", "2.3.1", "https://www.fruitchess.com/", "Fruit-2-3-1.exe", 2786)
    cm.set_multipv(10, 256)

    mas(
        "discocheck",
        "Lucas Braesch",
        "5.2.1",
        "https://github.com/lucasart",
        "DiscoCheck.exe",
        2890,
        nodes_compatible=True,
    )

    cm = mas(
        "gaviota",
        "Miguel A. Ballicora",
        "1.0",
        "https://sites.google.com/site/gaviotachessengine",
        "gaviota-1.0-win32.exe",
        2950,
        nodes_compatible=True,
    )
    cm.set_multipv(10, 32)

    cm = mas(
        "rybka",
        "Vasik Rajlich",
        "2.3.2a 32-bit",
        "https://rybkachess.com/",
        "Rybka v2.3.2a.w32.exe",
        2936,
        nodes_compatible=True,
    )
    cm.set_uci_option("Max CPUs", "1")
    cm.set_multipv(10, 100)

    cm = mas(
        "critter",
        "Richard Vida",
        "1.6a 32bit",
        "https://www.vlasak.biz/critter/",
        "Critter_1.6a_32bit.exe",
        3091,
        nodes_compatible=True,
    )
    cm.set_multipv(10, 100)

    cm = mas(
        "texel",
        "Peter Österlund",
        "1.08 64bit",
        "https://github.com/peterosterlund2/texel",
        "texel64old.exe",
        3100,
        nodes_compatible=True,
    )
    cm.set_multipv(10, 256)

    mas("gull", "Vadim Demichev", "3 32bit", "https://sourceforge.net/projects/gullchess/", "Gull 3 w32 XP.exe", 3125)
    # cm.set_multipv(10, 64) Da problemas

    mas("irina", "Lucas Monge", "0.24", "https://github.com/lukasmonk/irina", "irina.exe", 1600)
    mas("k30", "Lucas Monge", "1.0.1", "", "k30.exe", 2400)
    
    mas(
        "rodentii",
        "Pawel Koziol",
        "0.9.64",
        "https://www.pkoziol.cal24.pl/rodent/rodent.htm",
        "RodentII_x32.exe",
        2912,
        nodes_compatible=True,
    )

    mas(
        "amyan",
        "Antonio Dieguez R.",
        "1.72",
        "https://www.pincha.cl/amyan/amyane.html",
        "amyan.exe",
        2575,
        emulate_movetime=True,
        nodes_compatible=True,
    )

    cm = mas(
        "hamsters",
        "Alessandro Scotti",
        "0.5",
        "https://walkofmind.com/programming/chess/hamsters.htm",
        "Hamsters.exe",
        2487,
        nodes_compatible=True,
    )
    cm.set_uci_option("OwnBook", "false")
    cm.remove_log("problem_log.txt")

    cm = mas(
        "toga",
        "WHMoweryJr,Thomas Gaksch,Fabien Letouzey",
        "deepTogaNPS 1.9.6",
        "https://www.computerchess.info/tdbb/phpBB3/viewtopic.php?f=9&t=357",
        "DeepToga1.9.6nps.exe",
        2843,
        emulate_movetime=True,
    )
    cm.set_multipv(10, 40)
    cm.name = "DeepToga1.9.6nps"

    mas("greko98", "Vladimir Medvedev", "9.8", "https://sourceforge.net/projects/greko", "GreKo98a.exe", 2500)

    mas("greko", "Vladimir Medvedev", "12.9", "https://sourceforge.net/projects/greko", "GreKo.exe", 2508)

    mas("delfi", "Fabio Cavicchio", "5.4", "https://www.msbsoftware.it/delfi/", "delfi.exe", 2695, emulate_movetime=True)

    mas("monarch", "Steve Maughan", "1.7", "https://www.monarchchess.com/", "Monarch(v1.7).exe", 1985)

    mas(
        "andscacs",
        "Daniel José Queraltó",
        "0.9432n",
        "https://www.amateurschach.de/main/_download.htm",
        "andscacs_32_no_popcnt.exe",
        3264,
        nodes_compatible=True,
    )

    mas(
        "arminius",
        "Volker Annus",
        "2017-01-01",
        "https://www.nnuss.de/Hermann/Arminius2017-01-01.zip",
        "Arminius2017-01-01-32Bit.exe",
        2662,
        emulate_movetime=True,
        nodes_compatible=True,
    )

    mas(
        "wildcat",
        "Igor Korshunov",
        "8",
        "https://www.igorkorshunov.narod.ru/WildCat",
        "WildCat_8.exe",
        2627,
        emulate_movetime=True,
    )

    mas("demolito", "Lucas Braesch", "32bit", "https://github.com/lucasart/Demolito", "demolito_32bit_old.exe", 2627)

    cm = mas("zappa", "Anthony Cozzie", "1.1", "https://www.acoz.net/zappa/", "zappa.exe", 2581, nodes_compatible=True)
    cm.remove_log("zappa_log.txt")

    cm = mas(
        "houdini", "Robert Houdart", "1.5a", "https://www.cruxis.com/chess/houdini.htm", "Houdini_15a_w32.exe", 3093
    )
    cm.set_multipv(10, 16)

    cm = mas(
        "hannibal",
        "Samuel N. Hamilton and Edsel G. Apostol",
        "1.4b",
        "https://sites.google.com/site/edapostol/hannibal",
        "Hannibal1.4bx32.exe",
        3000,
    )
    cm.remove_log("logfile.txt")

    mas("paladin", "Ankan Banerjee", "0.1", "https://github.com/ankan-ban/chess_cpu", "Paladin_32bits_old.exe", 2254)

    mas(
        "cdrill",
        "Ferdinand Mosca",
        "1800 Build 4",
        "https://sites.google.com/view/cdrill",
        "CDrill_1800_Build_4.exe",
        1800,
    )

    mas(
        "cdrill2000",
        "Ferdinand Mosca",
        "2000",
        "https://sites.google.com/view/cdrill",
        "cdrill_2000.exe",
        2000,
    )

    cm = mas(
        "gambitfruit",
        "Ryan Benitez, Thomas Gaksch and Fabien Letouzey",
        "Beta 4bx",
        "https://github.com/lazydroid/gambit-fruit",
        "gfruit.exe",
        2750,
        nodes_compatible=True,
    )
    cm.name = "Gambit-fruit"

    is_bmi2 = FasterCode.is_bmi2()

    try:
        mas("patricia", "Adam Kulju", "4 v2", "https://github.com/Adam-Kulju/Patricia", "patricia_4_v2.exe", 3500)
    except:
        pass

    # 32 bits permanece Komodo 12 64 bit Komodo 13
    if is_bmi2:
        cm = mas(
            "komodo",
            "Don Dailey, Larry Kaufman, Mark Lefler, Dmitry Pervov, Dietrich Kappe",
            "Dragon 1",
            "https://komodochess.com/",
            "dragon-64bit-avx2.exe",
            3529,
            nodes_compatible=True,
        )
    else:
        cm = mas(
            "komodo",
            "Don Dailey, Larry Kaufman, Mark Lefler",
            "13.02 64",
            "https://komodochess.com/",
            "komodo-13.02-64bit.exe",
            3406,
        )
    cm.set_uci_option("Hash", "64")
    cm.set_uci_option("Threads", "2")
    cm.set_multipv(10, 218)

    is_avx2 = "avx2" in FasterCode.get_cpu_flags()

    if is_bmi2:
        cm = mas(
            "lc0",
            "The LCZero Authors",
            "v0.32.1",
            "https://github.com/LeelaChessZero",
            "lc0_dnnl.exe",
            3300,
            nodes_compatible=True,
            emulate_movetime=True,
        )
    elif is_avx2:
        cm = mas(
            "lc0",
            "The LCZero Authors",
            "v0.32.1",
            "https://github.com/LeelaChessZero",
            "lc0.exe",
            3300,
            nodes_compatible=True,
            emulate_movetime=True,
        )
    cm.set_uci_option("Threads", "2")
    cm.set_multipv(10, 500)

    cm = mas(
        "stockfish",
        "T. Romstad, M. Costalba, J. Kiiski, G. Linscott",
        "19",
        "https://stockfishchess.org/",
        "stockfish-windows-x86-64-universal.exe",
        3700,
        nodes_compatible=True,
    )
    cm.set_uci_option("Ponder", "false")
    cm.set_uci_option("Threads", "2")
    cm.set_uci_option("Hash", "64")
    cm.set_multipv(10, 256)

    if is_avx2:
        cm = mas(
            "arhanpassant",
            "Arhan Canli",
            "0.13.0",
            "https://arhanpassant.com/engine",
            "arhanpassant-windows-x86_64-avx2.exe",
            3500,
            nodes_compatible=True,
        )

    levels = list(range(1100, 2000, 100)) + [2200]
    for level in levels:
        cm = mas(
            f"maia-{level}",
            "Reid McIlroy-Young,Ashton Anderson,Siddhartha Sen,Jon Kleinberg,Russell Wang + LcZero team",
            str(level),
            "https://www.maiachess.com/",
            "lc0.exe",
            level,
            folder="maia",
            nodes_compatible=True,
        )
        cm.set_uci_option("WeightsFile", f"maia-{level}.pb.gz")
        cm.path_exe = Util.relative_path(Util.opj(folder_engines, "maia", "lc0.exe"))
        cm.name = f"Maia-{level}"
        cm.set_uci_option("Ponder", "false")
        cm.set_uci_option("Hash", "8")
        cm.set_uci_option("Threads", "1")
        cm.set_nodes_maia(level)

    return dic_engines


def li_engines_fixed_elo() -> tuple:
    return (
        ("amyan", 1000, 2400),
        ("stockfish", 1400, 3100),
        ("rhetoric", 1300, 2600),
        ("cheng", 800, 2500),
        ("greko", 1600, 2400),
        ("hamsters", 1000, 2000),
        ("rybka", 1200, 2400),
        ("ufim", 700, 2000),
        ("texel", 700, 2500),
        ("eguzki", 1000, 2700),
        ("ct800", 1000, 2500),
        ("patricia", 500, 3000),
        ("k30", 0, 2000),
    )  # delfi  siempre juegan a mucho mas nivel
