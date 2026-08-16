"""
====================================================================
BOT DISCORD - TICKETS AUTOMATIQUES + MESSAGES DE BIENVENUE
====================================================================

Ce bot doit rester connecté en permanence (contrairement à
setup_coc_server.py qui se lance une fois puis s'arrête).

Fonctionnalités :
  1. Message de bienvenue automatique quand quelqu'un rejoint le
     serveur (dans le salon "welcome-hall" + attribution du rôle
     "Recrue")
  2. Panneau de tickets avec bouton dans le salon "tickets" :
     un clic crée un salon privé (visible uniquement par le membre
     + le staff), avec un bouton pour fermer le ticket

--------------------------------------------------------------------
INSTALLATION
--------------------------------------------------------------------
1. pip install discord.py --break-system-packages

2. Utilise le MÊME bot que pour setup_coc_server.py (même token,
   même application sur le Developer Portal). Assure-toi que
   l'intent "MESSAGE CONTENT INTENT" est aussi activé dans
   Privileged Gateway Intents si tu utilises des commandes textuelles.

3. Renseigne TOKEN et GUILD_ID en bas, ou en variables d'environnement
   DISCORD_TOKEN / DISCORD_GUILD_ID. Ne partage jamais ton token.

4. Lance-le APRÈS avoir exécuté setup_coc_server.py (pour que les
   salons/rôles attendus existent déjà) :
     python bot.py

5. Une fois le bot en ligne, va dans le salon "tickets" et tape :
     !panel
   Cela poste le panneau avec le bouton "Ouvrir un ticket".
   Le bot doit rester lancé pour que les boutons fonctionnent
   (héberge-le sur ton PC allumé, ou sur un petit serveur/VPS,
   ou un service comme Railway/Render si tu veux qu'il tourne 24/7).
--------------------------------------------------------------------
"""

import os
import discord
from discord.ext import commands
from dotenv import load_dotenv

load_dotenv()  # charge les variables depuis le fichier .env s'il existe

# ============================= CONFIG ==============================

TOKEN = os.environ.get("DISCORD_TOKEN")
GUILD_ID = int(os.environ.get("DISCORD_GUILD_ID", "0"))

if not TOKEN:
    raise SystemExit("DISCORD_TOKEN manquant : verifie ton fichier .env")
if GUILD_ID == 0:
    raise SystemExit("DISCORD_GUILD_ID manquant : verifie ton fichier .env")

WELCOME_CHANNEL_NAME = "🐺-welcome-hall"
TICKET_PANEL_CHANNEL_NAME = "tickets"
TICKET_CATEGORY_NAME = "─ TICKETS"          # catégorie où les tickets ouverts seront créés
AUTO_ROLE_ON_JOIN = "Recrue"                # rôle donné automatiquement à l'arrivée (None pour désactiver)

# --- Presentation des clans (salon "our-clans") ---
CLANS_CHANNEL_NAME = "our-clans"
# Chemin vers l'image a mettre en fond de l'embed. Doit etre un fichier
# present dans le MEME dossier que bot.py (ou un chemin absolu valide).
CLANS_BANNER_PATH = "banniere_recrutement_clan32.png"

CLANS_INFO = [
    {"name": "GetReady2Lose", "role": "Clan principal", "league": "Master 3"},
    {"name": "Meute", "role": "Clan feeder", "league": "Precise la ligue actuelle ici"},
]

# Couleur d'accent des embeds (theme loup blanc / glace)
THEME_COLOR = 0xF2F5F7

# Rôles qui peuvent voir tous les tickets et les fermer
STAFF_ROLE_NAMES = ["Leader", "Co-Leader", "Moderateur"]

# =====================================================================

intents = discord.Intents.default()
intents.guilds = True
intents.members = True
intents.message_content = True  # nécessaire pour la commande texte !panel

bot = commands.Bot(command_prefix="!", intents=intents)


# ---------------------------------------------------------------------
# VUE : bouton "Fermer le ticket" (dans chaque salon de ticket créé)
# ---------------------------------------------------------------------
class CloseTicketView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Fermer le ticket", style=discord.ButtonStyle.danger, custom_id="close_ticket_button")
    async def close_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        channel = interaction.channel
        is_staff = any(r.name in STAFF_ROLE_NAMES for r in interaction.user.roles)
        is_owner = channel.topic and str(interaction.user.id) in channel.topic

        if not (is_staff or is_owner):
            await interaction.response.send_message(
                "Tu n'as pas la permission de fermer ce ticket.", ephemeral=True
            )
            return

        await interaction.response.send_message(
            "Ticket fermé. Ce salon sera supprimé dans 5 secondes.", ephemeral=False
        )
        await discord.utils.sleep_until(discord.utils.utcnow() + __import__("datetime").timedelta(seconds=5))
        try:
            await channel.delete(reason=f"Ticket fermé par {interaction.user}")
        except discord.HTTPException:
            pass


# ---------------------------------------------------------------------
# VUE : bouton "Ouvrir un ticket" (panneau statique posté avec !panel)
# ---------------------------------------------------------------------
class TicketPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Ouvrir un ticket", style=discord.ButtonStyle.primary, custom_id="open_ticket_button", emoji=None)
    async def open_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        guild = interaction.guild
        member = interaction.user

        # Empêche un membre d'avoir 2 tickets ouverts en même temps
        existing = discord.utils.get(guild.text_channels, topic=f"ticket_owner:{member.id}")
        if existing:
            await interaction.response.send_message(
                f"Tu as déjà un ticket ouvert ici : {existing.mention}", ephemeral=True
            )
            return

        await interaction.response.send_modal(TicketReasonModal())


class TicketReasonModal(discord.ui.Modal, title="Ouvrir un ticket"):
    reason = discord.ui.TextInput(
        label="Motif de ta demande",
        style=discord.TextStyle.paragraph,
        placeholder="Ex: recrutement, question, signalement...",
        required=True,
        max_length=300,
    )

    async def on_submit(self, interaction: discord.Interaction):
        guild = interaction.guild
        member = interaction.user

        category = discord.utils.get(guild.categories, name=TICKET_CATEGORY_NAME)
        if category is None:
            category = await guild.create_category(TICKET_CATEGORY_NAME)

        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            member: discord.PermissionOverwrite(view_channel=True, send_messages=True, attach_files=True),
        }
        for role_name in STAFF_ROLE_NAMES:
            role = discord.utils.get(guild.roles, name=role_name)
            if role:
                overwrites[role] = discord.PermissionOverwrite(view_channel=True, send_messages=True)

        safe_name = "".join(c for c in member.display_name.lower() if c.isalnum() or c == "-") or "membre"
        channel = await guild.create_text_channel(
            f"ticket-{safe_name}",
            category=category,
            overwrites=overwrites,
            topic=f"ticket_owner:{member.id}",
            reason=f"Ticket ouvert par {member}",
        )

        embed = discord.Embed(
            title="Nouveau ticket",
            description=f"Ouvert par {member.mention}\n\n**Motif :**\n{self.reason.value}",
            color=THEME_COLOR,
        )
        staff_mentions = " ".join(
            discord.utils.get(guild.roles, name=r).mention
            for r in STAFF_ROLE_NAMES
            if discord.utils.get(guild.roles, name=r)
        )
        await channel.send(content=staff_mentions or None, embed=embed, view=CloseTicketView())

        await interaction.response.send_message(f"Ton ticket a été créé : {channel.mention}", ephemeral=True)


# ---------------------------------------------------------------------
# ÉVÉNEMENTS
# ---------------------------------------------------------------------
async def ensure_ticket_panel(guild: discord.Guild):
    channel = discord.utils.get(guild.text_channels, name=TICKET_PANEL_CHANNEL_NAME)
    if channel is None:
        print(f"Salon '{TICKET_PANEL_CHANNEL_NAME}' introuvable, panneau non posté.")
        return

    # Vérifie si le panneau existe déjà (évite les doublons au redémarrage)
    async for message in channel.history(limit=50):
        if message.author == bot.user and message.embeds and message.embeds[0].title == "Rejoindre la Meute":
            return  # déjà posté

    embed = discord.Embed(
        title="Rejoindre la Meute",
        description=(
            "Envie de rejoindre Ghost ou Meute, une question pour le staff, "
            "ou besoin d'aide ?\n"
            "Clique sur le bouton ci-dessous pour ouvrir un ticket privé."
        ),
        color=THEME_COLOR,
    )
    msg = await channel.send(embed=embed, view=TicketPanelView())
    try:
        await msg.pin()
    except discord.HTTPException:
        pass
    print(f"Panneau de tickets posté dans #{channel.name}")


def build_clans_embed() -> discord.Embed:
    """Construit l'embed de présentation des clans (texte façon Lethal Reign)."""
    embed = discord.Embed(title="Nos clans", color=THEME_COLOR)
    lines = []
    for clan in CLANS_INFO:
        lines.append(f"**{clan['name']}** — {clan['role']}")
        lines.append(f"» {clan['league']}")
        lines.append("")  # ligne vide = séparation visuelle entre clans
    embed.description = "\n".join(lines).strip()
    return embed


async def send_clans_post(channel: discord.TextChannel):
    """Envoie l'embed de présentation des clans avec l'image en fond, si dispo."""
    embed = build_clans_embed()
    file = None

    if CLANS_BANNER_PATH and os.path.isfile(CLANS_BANNER_PATH):
        filename = os.path.basename(CLANS_BANNER_PATH)
        file = discord.File(CLANS_BANNER_PATH, filename=filename)
        embed.set_image(url=f"attachment://{filename}")
    else:
        print(f"Image '{CLANS_BANNER_PATH}' introuvable, embed envoyé sans image.")

    if file:
        await channel.send(embed=embed, file=file)
    else:
        await channel.send(embed=embed)


async def ensure_clans_post(guild: discord.Guild):
    """Poste automatiquement la présentation des clans si elle n'existe pas déjà."""
    channel = discord.utils.get(guild.text_channels, name=CLANS_CHANNEL_NAME)
    if channel is None:
        print(f"Salon '{CLANS_CHANNEL_NAME}' introuvable, presentation des clans non postée.")
        return

    async for message in channel.history(limit=50):
        if message.author == bot.user and message.embeds and message.embeds[0].title == "Nos clans":
            return  # déjà posté

    await send_clans_post(channel)
    print(f"Presentation des clans postée dans #{channel.name}")


@bot.event
async def on_ready():
    # Réenregistre les vues persistantes (boutons) pour qu'elles marchent
    # même après un redémarrage du bot
    bot.add_view(TicketPanelView())
    bot.add_view(CloseTicketView())
    print(f"Connecté en tant que {bot.user}")

    guild = bot.get_guild(GUILD_ID)
    if guild:
        await ensure_ticket_panel(guild)
        await ensure_clans_post(guild)
    else:
        print("GUILD_ID invalide ou bot pas encore synchro avec le serveur.")


@bot.event
async def on_member_join(member: discord.Member):
    guild = member.guild
    channel = discord.utils.get(guild.text_channels, name=WELCOME_CHANNEL_NAME)
    if channel:
        embed = discord.Embed(
            title="Un nouveau loup rejoint la meute",
            description=(
                f"Bienvenue {member.mention}, sur le territoire de Ghost.\n\n"
                "Consulte le règlement puis rends-toi dans le salon tickets "
                "pour candidater à Ghost ou Meute, ou poser une question au staff."
            ),
            color=THEME_COLOR,
        )
        embed.set_thumbnail(url=member.display_avatar.url)
        await channel.send(embed=embed)

    if AUTO_ROLE_ON_JOIN:
        role = discord.utils.get(guild.roles, name=AUTO_ROLE_ON_JOIN)
        if role:
            try:
                await member.add_roles(role, reason="Rôle automatique à l'arrivée")
            except discord.Forbidden:
                print(f"Impossible d'attribuer le rôle {AUTO_ROLE_ON_JOIN} (permissions insuffisantes)")


@bot.command(name="panel")
@commands.has_permissions(administrator=True)
async def panel(ctx: commands.Context):
    """Poste le panneau de tickets dans le salon où la commande est tapée."""
    embed = discord.Embed(
        title="Support / Recrutement",
        description=(
            "Besoin d'aide, envie de rejoindre le clan, ou une question pour le staff ?\n"
            "Clique sur le bouton ci-dessous pour ouvrir un ticket privé."
        ),
        color=0x2B2D31,
    )
    await ctx.send(embed=embed, view=TicketPanelView())
    try:
        await ctx.message.delete()
    except discord.HTTPException:
        pass


if __name__ == "__main__":
    bot.run(TOKEN)