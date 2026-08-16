"""
====================================================================
SCRIPT DE RECREATION COMPLETE D'UN SERVEUR DISCORD - STRUCTURE COC
Version avec permissions granulaires par rôle ET par salon
====================================================================

Ce script :
  1. Supprime TOUS les salons, catégories et rôles existants
  2. Recrée les rôles (Leader, Co-Leader, Moderateur, Elder,
     Membre Principal, Membre Feeder, Recrue, Bot)
  3. Recrée catégories + salons, sans emoji, style épuré
  4. Applique des permissions PRÉCISES par rôle sur CHAQUE salon
     (pas juste "visible / pas visible" : lecture seule, écriture,
     gestion, etc. peuvent différer d'un salon à l'autre même dans
     la même catégorie)

⚠️ ACTION IRRÉVERSIBLE. Sauvegarde avant de lancer.

--------------------------------------------------------------------
INSTALLATION
--------------------------------------------------------------------
1. pip install discord.py --break-system-packages
2. Renseigne TOKEN et GUILD_ID plus bas. Ne partage jamais ton token.
3. python main.py
--------------------------------------------------------------------

--------------------------------------------------------------------
COMMENT LIRE / MODIFIER LA STRUCTURE
--------------------------------------------------------------------
Chaque salon a un champ "perms" qui est un dict :
    { "everyone": "hidden", "leader": "manage", "principal": "write" }

Les clés possibles sont "everyone" + les clés de ROLE_KEYS
(leader, coleader, mod, elder, principal, feeder, recrue, bot).

Les niveaux disponibles sont définis dans PERMISSION_LEVELS :
    - "hidden" : ne voit même pas le salon
    - "read"   : voit et lit, ne peut pas écrire
    - "write"  : voit, lit, écrit, envoie fichiers/liens
    - "manage" : comme write + peut gérer les messages/le salon

Si un rôle n'est PAS mentionné dans "perms" pour un salon, il hérite
automatiquement des permissions de la CATÉGORIE (comportement natif
Discord). C'est pourquoi chaque catégorie a aussi son propre "perms"
qui sert de valeur par défaut pour tous ses salons.
--------------------------------------------------------------------
"""

import os
import asyncio
import discord
from dotenv import load_dotenv

load_dotenv()  # charge les variables depuis le fichier .env s'il existe

# ============================= CONFIG ==============================

TOKEN = os.environ.get("DISCORD_TOKEN")
GUILD_ID = int(os.environ.get("DISCORD_GUILD_ID", "0"))

if not TOKEN:
    raise SystemExit("DISCORD_TOKEN manquant : verifie ton fichier .env")
if GUILD_ID == 0:
    raise SystemExit("DISCORD_GUILD_ID manquant : verifie ton fichier .env")

CLAN_PRINCIPAL_NAME = os.environ.get("CLAN_PRINCIPAL_NAME")
CLAN_FEEDER_NAME = os.environ.get("CLAN_FEEDER_NAME")

CATEGORY_PREFIX = "─"

# Couleur d'accent utilisee pour les embeds (theme loup blanc / glace / Winterfell)
THEME_COLOR = 0xF2F5F7   # blanc glace, presque blanc pur mais lisible dans Discord

# ============================ ROLES =================================
# Palette "loup blanc / glace" : du blanc pur (Leader) au gris loup fonce (Recrue)

ROLES = [
    {"name": "Leader",           "color": 0xFFFFFF, "hoist": True,  "mentionable": True,  "permissions": discord.Permissions(administrator=True)},
    {"name": "Co-Leader",        "color": 0xD9E4EA, "hoist": True,  "mentionable": True,  "permissions": discord.Permissions(manage_channels=True, manage_roles=True, kick_members=True, manage_messages=True, mention_everyone=True)},
    {"name": "Moderateur",       "color": 0xAFC4D0, "hoist": True,  "mentionable": True,  "permissions": discord.Permissions(manage_messages=True, kick_members=True, mute_members=True, moderate_members=True)},
    {"name": "Elder",            "color": 0x8FA8B5, "hoist": True,  "mentionable": True,  "permissions": discord.Permissions(manage_messages=False)},
    {"name": "Membre Principal", "color": 0x6E8896, "hoist": True,  "mentionable": False, "permissions": discord.Permissions.none()},
    {"name": "Membre Feeder",    "color": 0x5C7280, "hoist": True,  "mentionable": False, "permissions": discord.Permissions.none()},
    {"name": "Recrue",           "color": 0x46555C, "hoist": True,  "mentionable": False, "permissions": discord.Permissions.none()},
    {"name": "Bot",              "color": 0x2C3E45, "hoist": False, "mentionable": False, "permissions": discord.Permissions(send_messages=True, embed_links=True, attach_files=True)},
]

ROLE_KEYS = {
    "leader": "Leader",
    "coleader": "Co-Leader",
    "mod": "Moderateur",
    "elder": "Elder",
    "principal": "Membre Principal",
    "feeder": "Membre Feeder",
    "recrue": "Recrue",
    "bot": "Bot",
}

# Groupes pratiques réutilisés dans plusieurs "perms" ci-dessous
STAFF = ["leader", "coleader", "mod"]
STAFF_PLUS_ELDER = STAFF + ["elder"]
PRINCIPAL_TEAM = STAFF_PLUS_ELDER + ["principal"]
FEEDER_TEAM = STAFF_PLUS_ELDER + ["feeder", "recrue"]
ALL_MEMBERS = STAFF_PLUS_ELDER + ["principal", "feeder", "recrue"]


def perms(everyone="hidden", **role_levels):
    """Petit helper pour écrire les perms plus vite :
    perms(everyone="hidden", leader="manage", principal="write")
    """
    d = {"everyone": everyone}
    d.update(role_levels)
    return d


def perms_for(roles_write, roles_manage=None, everyone="hidden"):
    """Donne 'write' à une liste de rôles et 'manage' à une autre (staff)."""
    roles_manage = roles_manage or []
    d = {"everyone": everyone}
    for r in roles_manage:
        d[r] = "manage"
    for r in roles_write:
        if r not in d:
            d[r] = "write"
    return d


# ==================== NIVEAUX DE PERMISSIONS =========================

def level_to_overwrite(level: str) -> discord.PermissionOverwrite:
    if level == "hidden":
        return discord.PermissionOverwrite(view_channel=False)
    if level == "read":
        return discord.PermissionOverwrite(
            view_channel=True, send_messages=False, add_reactions=True,
            connect=True, speak=False, read_message_history=True,
        )
    if level == "write":
        return discord.PermissionOverwrite(
            view_channel=True, send_messages=True, add_reactions=True,
            attach_files=True, embed_links=True, read_message_history=True,
            connect=True, speak=True, stream=True,
        )
    if level == "manage":
        return discord.PermissionOverwrite(
            view_channel=True, send_messages=True, add_reactions=True,
            attach_files=True, embed_links=True, read_message_history=True,
            manage_messages=True, connect=True, speak=True, stream=True,
            mute_members=True, deafen_members=True, move_members=True,
        )
    raise ValueError(f"Niveau de permission inconnu: {level}")


def cat_name(name: str) -> str:
    return f"{CATEGORY_PREFIX} {name.upper()}"


def chan_name(name: str) -> str:
    return name.lower().replace(" ", "-")


# Logos loup (uniquement sur certains salons thematiques, pas partout)
WOLF = "🐺"
PAW = "🐾"


def chan_name_icon(name: str, icon: str) -> str:
    return f"{icon}-{chan_name(name)}"


# ========================= STRUCTURE SERVEUR =========================
# "perms" = dict de niveaux par rôle (voir doc en haut du fichier).
# Un salon sans "perms" hérite intégralement de sa catégorie.

STRUCTURE = [
    {
        "category": cat_name("Gateway"),
        "perms": perms(everyone="read"),  # tout le monde peut lire par défaut ici
        "text": [
            {"name": chan_name_icon("Rules", PAW), "topic": "Reglement du serveur et du clan",
             "perms": perms_for(roles_write=[], roles_manage=STAFF, everyone="read")},
            {"name": chan_name_icon("Welcome-Hall", WOLF), "topic": "Presente-toi ici",
             "perms": perms_for(roles_write=ALL_MEMBERS, roles_manage=STAFF, everyone="write")},
        ],
        "voice": [],
    },
    {
        "category": cat_name("Annonces"),
        "perms": perms(everyone="read"),
        "text": [
            {"name": chan_name("Community"), "topic": "Annonces officielles du serveur",
             "perms": perms_for(roles_write=[], roles_manage=STAFF, everyone="read")},
            {"name": chan_name("Updates"), "topic": "Actualites Clash of Clans",
             "perms": perms_for(roles_write=[], roles_manage=STAFF_PLUS_ELDER, everyone="read")},
        ],
        "voice": [],
    },
    {
        "category": cat_name("Support"),
        "perms": perms(everyone="read"),
        "text": [
            {"name": chan_name("Our-Clans"), "topic": "Presentation des clans de la famille",
             "perms": perms_for(roles_write=[], roles_manage=STAFF, everyone="read")},
            {"name": chan_name("Showcase-Bases"), "topic": "Partage de plans de village",
             "perms": perms_for(roles_write=ALL_MEMBERS, roles_manage=STAFF, everyone="hidden")},
            {"name": chan_name("Tickets"), "topic": "Ouvre un ticket pour contacter le staff",
             "perms": perms_for(roles_write=ALL_MEMBERS + ["recrue"], roles_manage=STAFF, everyone="read")},
        ],
        "voice": [],
    },
    {
        "category": cat_name(CLAN_PRINCIPAL_NAME),
        "perms": perms_for(roles_write=PRINCIPAL_TEAM, roles_manage=STAFF, everyone="hidden"),
        "text": [
            {"name": chan_name_icon("Chat-Principal", WOLF), "topic": "Discussion generale du clan principal"},
            {"name": chan_name("Guerre"), "topic": "Suivi des guerres de clan"},
            {"name": chan_name("Donations"), "topic": "Demandes et echanges de troupes"},
            {"name": chan_name("Stats"), "topic": "Statistiques et resultats du clan",
             "perms": perms_for(roles_write=[], roles_manage=STAFF_PLUS_ELDER,
                                 everyone="hidden")},  # stats en lecture seule pour les membres
        ],
        "voice": [
            {"name": chan_name_icon("Vocal Principal", WOLF)},
            {"name": chan_name("Vocal Guerre")},
        ],
    },
    {
        "category": cat_name(CLAN_FEEDER_NAME),
        "perms": perms_for(roles_write=FEEDER_TEAM, roles_manage=STAFF, everyone="hidden"),
        "text": [
            {"name": chan_name("Chat-Feeder"), "topic": "Discussion generale du clan feeder"},
            {"name": chan_name("Guerre-Feeder"), "topic": "Suivi des guerres du clan feeder"},
            {"name": chan_name("Donations-Feeder"), "topic": "Demandes et echanges de troupes"},
            {"name": chan_name("Stats-Feeder"), "topic": "Statistiques et resultats du clan feeder",
             "perms": perms_for(roles_write=[], roles_manage=STAFF_PLUS_ELDER, everyone="hidden")},
        ],
        "voice": [
            {"name": chan_name("Vocal Feeder")},
        ],
    },
    {
        "category": cat_name("CWL"),
        "perms": perms_for(roles_write=ALL_MEMBERS, roles_manage=STAFF, everyone="hidden"),
        "text": [
            {"name": chan_name("Strategy"), "topic": "Partage de strategies d'attaque"},
            {"name": chan_name("Replays"), "topic": "Replays et clips d'attaques"},
            {"name": chan_name_icon("Hall-Of-Fame", WOLF), "topic": "Meilleurs resultats et records du clan",
             "perms": perms_for(roles_write=[], roles_manage=STAFF, everyone="hidden",)},
        ],
        "voice": [],
    },
    {
        "category": cat_name("Communaute"),
        "perms": perms(everyone="write"),  # public, tout le monde peut écrire
        "text": [
            {"name": chan_name("Flood"), "topic": "Discussion libre"},
            {"name": chan_name("Leak"), "topic": "Fuites et infos Clash of Clans"},
        ],
        "voice": [],
    },
    {
        "category": cat_name("Socials"),
        "perms": perms(everyone="read"),
        "text": [
            {"name": chan_name("Twitter"), "topic": "Lien vers notre Twitter/X",
             "perms": perms_for(roles_write=[], roles_manage=STAFF, everyone="read")},
            {"name": chan_name("Youtube"), "topic": "Lien vers notre chaine YouTube",
             "perms": perms_for(roles_write=[], roles_manage=STAFF, everyone="read")},
        ],
        "voice": [],
    },
    {
        "category": cat_name("Voice Hub"),
        "perms": perms(everyone="write"),
        "text": [],
        "voice": [
            {"name": chan_name("Lounge")},
            {"name": chan_name("Chill")},
        ],
    },
    {
        "category": cat_name("Staff"),
        "perms": perms_for(roles_write=[], roles_manage=STAFF, everyone="hidden"),
        "text": [
            {"name": chan_name_icon("Staff-Chat", PAW), "topic": "Discussion reservee au staff"},
            {"name": chan_name("Decisions"), "topic": "Suivi des recrues et exclusions"},
        ],
        "voice": [
            {"name": chan_name("Vocal Staff")},
        ],
    },
]

# ========================================================================


async def wipe_guild(guild: discord.Guild):
    print("Suppression des salons existants...")
    for channel in list(guild.channels):
        try:
            await channel.delete(reason="Reset complet du serveur")
            print(f"   - Supprime: {channel.name}")
        except discord.Forbidden:
            print(f"   ! Permission refusee pour supprimer: {channel.name}")
        except discord.HTTPException as e:
            print(f"   ! Erreur suppression {channel.name}: {e}")

    print("Suppression des roles existants...")
    for role in list(guild.roles):
        if role.is_default() or role.managed:
            continue
        try:
            await role.delete(reason="Reset complet du serveur")
            print(f"   - Supprime: {role.name}")
        except discord.Forbidden:
            print(f"   ! Permission refusee pour supprimer: {role.name}")
        except discord.HTTPException as e:
            print(f"   ! Erreur suppression {role.name}: {e}")


async def create_roles(guild: discord.Guild) -> dict:
    print("Creation des roles...")
    created = {}
    for role_def in reversed(ROLES):
        role = await guild.create_role(
            name=role_def["name"],
            colour=discord.Colour(role_def["color"]),
            hoist=role_def["hoist"],
            mentionable=role_def["mentionable"],
            permissions=role_def["permissions"],
            reason="Setup initial du serveur",
        )
        created[role_def["name"]] = role
        print(f"   - Cree: {role.name}")
        await asyncio.sleep(0.3)

    role_map = {key: created[name] for key, name in ROLE_KEYS.items()}
    return role_map


def build_overwrites(guild: discord.Guild, role_map: dict, perms_dict: dict) -> dict:
    """Convertit un dict {'everyone': 'hidden', 'leader': 'manage', ...}
    en dict {Role/@everyone: PermissionOverwrite} utilisable par discord.py.
    """
    if not perms_dict:
        return {}

    overwrites = {}
    for key, level in perms_dict.items():
        target = guild.default_role if key == "everyone" else role_map.get(key)
        if target is None:
            continue
        overwrites[target] = level_to_overwrite(level)

    # Le bot doit toujours pouvoir voir/écrire, sauf indication contraire explicite
    bot_role = role_map.get("bot")
    if bot_role and bot_role not in overwrites:
        overwrites[bot_role] = level_to_overwrite("manage")

    return overwrites


async def create_structure(guild: discord.Guild, role_map: dict):
    print("Creation des categories et salons...")
    for cat_def in STRUCTURE:
        cat_overwrites = build_overwrites(guild, role_map, cat_def.get("perms"))
        category = await guild.create_category(cat_def["category"], overwrites=cat_overwrites, reason="Setup initial")
        print(f"   [categorie] {category.name}")
        await asyncio.sleep(0.3)

        for text_def in cat_def.get("text", []):
            # Si le salon définit ses propres "perms", elles remplacent
            # celles de la catégorie. Sinon on ne met AUCUN overwrite sur
            # le salon => il hérite nativement des perms de la catégorie.
            if "perms" in text_def:
                chan_overwrites = build_overwrites(guild, role_map, text_def["perms"])
            else:
                chan_overwrites = {}

            channel = await guild.create_text_channel(
                text_def["name"],
                category=category,
                topic=text_def.get("topic", ""),
                overwrites=chan_overwrites,
                reason="Setup initial",
            )
            print(f"      [texte] {channel.name}")
            await asyncio.sleep(0.3)

        for voice_def in cat_def.get("voice", []):
            if "perms" in voice_def:
                chan_overwrites = build_overwrites(guild, role_map, voice_def["perms"])
            else:
                chan_overwrites = {}

            channel = await guild.create_voice_channel(
                voice_def["name"],
                category=category,
                overwrites=chan_overwrites,
                reason="Setup initial",
            )
            print(f"      [vocal] {channel.name}")
            await asyncio.sleep(0.3)


async def post_welcome_messages(guild: discord.Guild):
    rules_channel = discord.utils.get(guild.text_channels, name=chan_name_icon("Rules", PAW))
    if rules_channel:
        embed = discord.Embed(
            title="Le Reglement de la Meute",
            description=(
                "Comme Ghost veille sur Winterfell, quelques regles simples "
                "assurent l'harmonie du clan.\n\n"
                "1. Respect entre membres, pas d'insultes ni de discrimination\n"
                "2. Participe aux guerres de clan (Ghost & Meute)\n"
                "3. Pas de spam / pub non autorisee\n"
                "4. Utilise les bons salons pour les bons sujets\n"
                "5. Le staff a le dernier mot en cas de litige\n\n"
                "*\"Le loup solitaire meurt, mais la meute survit.\"*"
            ),
            color=THEME_COLOR,
        )
        await rules_channel.send(embed=embed)

    welcome_channel = discord.utils.get(guild.text_channels, name=chan_name_icon("Welcome-Hall", WOLF))
    if welcome_channel:
        embed = discord.Embed(
            title="Bienvenue dans la Meute",
            description=(
                "Bienvenue sur le territoire de Ghost.\n\n"
                "Ici, deux clans avancent ensemble : **Ghost**, le clan principal, "
                "et **Meute**, notre clan feeder ou grandissent les futurs guerriers.\n\n"
                "Presente-toi dans ce salon et un membre du staff t'attribuera ton role."
            ),
            color=THEME_COLOR,
        )
        await welcome_channel.send(embed=embed)


async def main():
    intents = discord.Intents.default()
    intents.guilds = True
    intents.members = True

    client = discord.Client(intents=intents)

    @client.event
    async def on_ready():
        print(f"Connecte en tant que {client.user}")
        guild = client.get_guild(GUILD_ID)
        if guild is None:
            print("Serveur introuvable. Verifie GUILD_ID et que le bot est bien invite dessus.")
            await client.close()
            return

        print(f"Serveur cible: {guild.name} ({guild.id})")
        confirm = input(
            "\nCeci va TOUT supprimer (salons + roles) sur ce serveur "
            "et recreer la structure Clash of Clans.\nTaper 'OUI' pour confirmer: "
        )
        if confirm.strip().upper() != "OUI":
            print("Annule.")
            await client.close()
            return

        await wipe_guild(guild)
        role_map = await create_roles(guild)
        await create_structure(guild, role_map)
        await post_welcome_messages(guild)

        print("\nServeur recree avec succes.")
        await client.close()

    await client.start(TOKEN)


if __name__ == "__main__":
    asyncio.run(main())