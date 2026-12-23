import asyncio
import html
import io
import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import discord
from discord.ext import commands
from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

TOKEN = os.getenv("DISCORD_TOKEN")
PREFIX = os.getenv("PREFIX", ".")
PROTECTED_ROLE_ID = int(os.getenv("PROTECTED_ROLE_ID", "1578832764642263232"))
REGISTER_CHANNEL_ID = int(os.getenv("REGISTER_CHANNEL_ID", "0"))
ACCESS_ROLE_ID = int(os.getenv("ACCESS_ROLE_ID", "0"))
ACCESS_COMMAND_ROLE_ID = int(os.getenv("ACCESS_COMMAND_ROLE_ID", "0"))
TICKET_CHANNEL_ID = int(os.getenv("TICKET_CHANNEL_ID", "0"))
TICKET_CATEGORY_ID = int(os.getenv("TICKET_CATEGORY_ID", "0"))
STAFF_ROLE_ID = int(os.getenv("STAFF_ROLE_ID", "0"))
TICKET_ARCHIVE_CHANNEL_ID = int(os.getenv("TICKET_ARCHIVE_CHANNEL_ID", "0"))

WARNINGS_FILE = BASE_DIR / "data" / "warnings.json"
TICKET_STATE_FILE = BASE_DIR / "data" / "tickets.json"

if not TOKEN or TOKEN == "BURAYA_BOT_TOKEN_YAZ":
    raise SystemExit("DISCORD_TOKEN tanımlanmamış. .env dosyasını düzenleyin.")


intents = discord.Intents.default()
intents.guilds = True
intents.guild_messages = True
intents.message_content = True
intents.members = True

bot = commands.Bot(command_prefix=PREFIX, intents=intents, help_command=None)
ticket_lock = asyncio.Lock()


def read_json(path: Path, default):
    try:
        with path.open("r", encoding="utf-8") as file:
            return json.load(file)
    except FileNotFoundError:
        return default
    except json.JSONDecodeError as error:
        print(f"JSON dosyası okunamadı ({path}): {error}")
        return default


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)


def parse_duration(value: str | None) -> int | None:
    if not value:
        return None
    match = re.fullmatch(r"(\d+)(s|sn|m|dk|h|sa|d|gün)", value.strip(), re.I)
    if not match:
        return None
    amounts = {
        "s": 1,
        "sn": 1,
        "m": 60,
        "dk": 60,
        "h": 3600,
        "sa": 3600,
        "d": 86400,
        "gün": 86400,
    }
    return int(match.group(1)) * amounts[match.group(2).lower()]


def format_duration(seconds: int) -> str:
    if seconds < 60:
        return f"{seconds} saniye"
    if seconds < 3600:
        return f"{seconds // 60} dakika"
    if seconds < 86400:
        return f"{seconds // 3600} saat"
    return f"{seconds // 86400} gün"


def format_name(name: str) -> str:
    words = name.strip().split()
    formatted = []
    for word in words:
        if word.startswith("İ"):
            first = "İ"
            rest = word[1:].replace("İ", "i").replace("I", "ı").lower()
        elif word.startswith("I"):
            first = "I"
            rest = word[1:].replace("I", "ı").lower()
        elif word.startswith("i"):
            first = "İ"
            rest = word[1:].replace("İ", "i").replace("I", "ı").lower()
        else:
            first = word[:1].upper()
            rest = word[1:].replace("İ", "i").replace("I", "ı").lower()
        formatted.append(first + rest)
    return " ".join(formatted)


def get_reason(args: list[str]) -> str:
    return " ".join(args).strip() or "Sebep belirtilmedi"


def can_moderate(message: discord.Message, member: discord.Member) -> bool:
    if member.id == message.guild.owner_id:
        return False
    if member.id == message.author.id:
        return False
    if PROTECTED_ROLE_ID in [role.id for role in member.roles]:
        return False
    return (
        message.guild.me.top_role.position > member.top_role.position
        and message.author.top_role.position > member.top_role.position
    )


async def get_member(message: discord.Message) -> discord.Member | None:
    if message.mentions:
        return message.mentions[0]
    parts = message.content.split()
    if len(parts) < 2:
        return None
    try:
        member_id = int(parts[1])
    except ValueError:
        return None
    member = message.guild.get_member(member_id)
    if member:
        return member
    try:
        return await message.guild.fetch_member(member_id)
    except discord.NotFound:
        return None


def ticket_panel() -> discord.Embed:
    embed = discord.Embed(
        title="GameShelf - Destek Merkezi",
        description=(
            "İhtiyacınıza uygun kategoriyi seçin, sana ve destek ekibine özel bir ticket kanalı açılsın.\n"
            "Teknik destek için uygulama sürümünü, hata mesajını ve varsa ekran görüntüsünü paylaşın.\n"
            "Paylaş, Perola, fotoğraf ve video içeriklerini paylaşma."
        ),
        color=discord.Color.blurple(),
    )
    embed.add_field(
        name="🛒 Satın Alım",
        value="Satın alım, premium\nerişim ve ödeme sorunları.",
        inline=True,
    )
    embed.add_field(
        name="💰 Bağış",
        value="GameShelf topluluğuna\ndestek ve bağış seçenekleri.",
        inline=True,
    )
    embed.add_field(
        name="❓ Genel Sorular",
        value="Uygulama ve topluluk\nhakkında merak ettikleriniz.",
        inline=True,
    )

    return embed


def ticket_welcome(channel: discord.TextChannel, owner: discord.User) -> discord.Embed:
    embed = discord.Embed(
        title=f"#{channel.name} kanalına hoş geldin!",
        description=(
            f"Bu, özel #{channel.name} kanalının doğuşu. "
            f"{owner.mention} tarafından açılan ticket"
        ),
        color=discord.Color.blurple(),
    )
    embed.set_footer(text="Ticket yetkilileri aşağıdaki butonları kullanabilir.")

    return embed


def escape_html(value) -> str:
    return html.escape(str(value), quote=True)


def create_ticket_html(
    channel: discord.TextChannel, messages: list[discord.Message]
) -> str:
    rows = []
    for message in messages:
        attachments = "".join(
            f'<div class="attachment"><a href="{escape_html(item.url)}">'
            f"{escape_html(item.filename)}</a></div>"
            for item in message.attachments
        )
        content = (
            f'<div class="content">{escape_html(message.content).replace(chr(10), "<br>")}</div>'
            if message.content
            else ""
        )
        rows.append(
            f"""
            <article class="message">
              <div class="author">{escape_html(message.author)}</div>
              <time>{escape_html(message.created_at.isoformat())}</time>
              {content}
              {attachments}
            </article>
            """
        )

    return f"""<!doctype html>
<html lang="tr">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{escape_html(channel.name)} Ticket Kaydı</title>
  <style>
    body {{ background:#313338; color:#f2f3f5; font-family:Arial,sans-serif; margin:0; padding:24px; }}
    main {{ max-width:900px; margin:auto; }}
    h1 {{ color:#fff; }}
    .message {{ background:#2b2d31; border-radius:8px; margin:12px 0; padding:14px; }}
    .author {{ color:#5865f2; font-weight:bold; display:inline; }}
    time {{ color:#b5bac1; font-size:12px; margin-left:8px; }}
    .content {{ margin-top:8px; white-space:pre-wrap; overflow-wrap:anywhere; }}
    .attachment {{ margin-top:8px; }}
    a {{ color:#00a8fc; }}
  </style>
</head>
<body>
  <main>
    <h1>{escape_html(channel.name)} Ticket Kaydı</h1>
    <p>Oluşturulma: {escape_html(channel.created_at.isoformat())}</p>
    {''.join(rows)}
  </main>
</body>
</html>"""


async def ensure_ticket_panel() -> None:
    channel = bot.get_channel(TICKET_CHANNEL_ID)
    if channel is None:
        channel = await bot.fetch_channel(TICKET_CHANNEL_ID)
    if not isinstance(channel, discord.TextChannel):
        raise RuntimeError("Ticket kanalı bulunamadı veya metin kanalı değil.")

    state = read_json(TICKET_STATE_FILE, {"nextNumber": 1})
    panel_message_id = state.get("panelMessageId")
    if panel_message_id:
        try:
            await channel.fetch_message(int(panel_message_id))
            return
        except discord.NotFound:
            pass

    embed = ticket_panel()
    panel = await channel.send(embed=embed, view=TicketPanelView())
    state["panelMessageId"] = str(panel.id)
    write_json(TICKET_STATE_FILE, state)


async def fetch_ticket_messages(channel: discord.TextChannel) -> list[discord.Message]:
    messages = []
    async for message in channel.history(limit=None, oldest_first=True):
        messages.append(message)
    return messages


class TicketPanelView(discord.ui.View):
    def __init__(self) -> None:
        super().__init__(timeout=None)

    @discord.ui.button(
        custom_id="ticket:purchase",
        label="Satın Alım",
        emoji="🛒",
        style=discord.ButtonStyle.primary,
    )
    async def purchase(self, interaction: discord.Interaction, _button):
        await create_ticket(interaction)

    @discord.ui.button(
        custom_id="ticket:donation",
        label="Bağış",
        emoji="💰",
        style=discord.ButtonStyle.success,
    )
    async def donation(self, interaction: discord.Interaction, _button):
        await create_ticket(interaction)

    @discord.ui.button(
        custom_id="ticket:general",
        label="Genel Sorular",
        emoji="❓",
        style=discord.ButtonStyle.secondary,
    )
    async def general(self, interaction: discord.Interaction, _button):
        await create_ticket(interaction)

    @discord.ui.button(
        custom_id="ticket:support",
        label="Destek",
        emoji="🔧",
        style=discord.ButtonStyle.danger,
    )
    async def support(self, interaction: discord.Interaction, _button):
        await create_ticket(interaction)


class TicketManageView(discord.ui.View):
    def __init__(self) -> None:
        super().__init__(timeout=None)

    @discord.ui.button(
        custom_id="ticketmanage:join",
        label="Ticket'a Katıl",
        emoji="👋",
        style=discord.ButtonStyle.primary,
    )
    async def join(self, interaction: discord.Interaction, _button):
        await join_ticket(interaction)

    @discord.ui.button(
        custom_id="ticketmanage:close",
        label="Ticketı Kapat",
        emoji="🔒",
        style=discord.ButtonStyle.danger,
    )
    async def close(self, interaction: discord.Interaction, _button):
        await close_ticket(interaction)


async def staff_check(interaction: discord.Interaction) -> bool:
    if STAFF_ROLE_ID not in [role.id for role in interaction.user.roles]:
        await interaction.response.send_message(
            "Bu butonu yalnızca ticket yetkilisi rolü kullanabilir.",
            ephemeral=True,
        )
        return False
    return True


async def join_ticket(interaction: discord.Interaction) -> None:
    if not await staff_check(interaction):
        return
    channel = interaction.channel
    if not isinstance(channel, discord.TextChannel) or not channel.name.startswith(
        "ticket-"
    ):
        await interaction.response.send_message(
            "Bu buton yalnızca ticket kanallarında kullanılabilir.",
            ephemeral=True,
        )
        return

    try:
        await channel.set_permissions(
            interaction.user,
            view_channel=True,
            send_messages=True,
            read_message_history=True,
        )
        await channel.send(f"👋 **{interaction.user}** ticket'a katıldı.")
        await interaction.response.send_message("Ticket'a katıldın.", ephemeral=True)
    except discord.HTTPException as error:
        print(f"Ticket katılma hatası: {error}")
        await interaction.response.send_message(
            "Ticket'a katılınamadı.", ephemeral=True
        )


async def close_ticket(interaction: discord.Interaction) -> None:
    if not await staff_check(interaction):
        return
    channel = interaction.channel
    if not isinstance(channel, discord.TextChannel) or not channel.name.startswith(
        "ticket-"
    ):
        await interaction.response.send_message(
            "Bu buton yalnızca ticket kanallarında kullanılabilir.",
            ephemeral=True,
        )
        return

    await interaction.response.send_message(
        "Ticket kapatılıyor...", ephemeral=True
    )
    try:
        archive_channel = await interaction.guild.fetch_channel(
            TICKET_ARCHIVE_CHANNEL_ID
        )
        if not isinstance(archive_channel, discord.TextChannel):
            raise RuntimeError("Ticket arşiv kanalı bulunamadı.")

        messages = await fetch_ticket_messages(channel)
        html_text = create_ticket_html(channel, messages)
        file = discord.File(
            io.BytesIO(html_text.encode("utf-8")),
            filename=f"{channel.name}.html",
        )
        await archive_channel.send(
            content=f"📄 **{channel.name}** ticket kaydı",
            file=file,
        )
        await channel.delete(reason="Ticket yetkilisi tarafından kapatıldı")
    except (discord.HTTPException, RuntimeError) as error:
        print(f"Ticket kapatma hatası: {error}")
        await interaction.followup.send(
            "Ticket kapatılamadı. Arşiv kanalı veya bot yetkilerini kontrol et.",
            ephemeral=True,
        )


async def create_ticket(interaction: discord.Interaction) -> None:
    await interaction.response.defer(ephemeral=True)
    try:
        category = await interaction.guild.fetch_channel(TICKET_CATEGORY_ID)
        staff_role = interaction.guild.get_role(STAFF_ROLE_ID)
        if not isinstance(category, discord.CategoryChannel):
            raise RuntimeError("Ticket kategorisi bulunamadı.")
        if staff_role is None:
            raise RuntimeError("Yetkili rolü bulunamadı.")

        async with ticket_lock:
            state = read_json(TICKET_STATE_FILE, {"nextNumber": 1})
            ticket_number = state.get("nextNumber", 1)
            if ticket_number > 100:
                ticket_number = 1
            state["nextNumber"] = 1 if ticket_number == 100 else ticket_number + 1
            write_json(TICKET_STATE_FILE, state)

        everyone = interaction.guild.default_role
        overwrites = {
            everyone: discord.PermissionOverwrite(view_channel=False),
            interaction.user: discord.PermissionOverwrite(
                view_channel=True,
                send_messages=True,
                read_message_history=True,
            ),
            staff_role: discord.PermissionOverwrite(
                view_channel=True,
                send_messages=True,
                read_message_history=True,
                manage_messages=True,
            ),
        }
        channel = await interaction.guild.create_text_channel(
            name=f"ticket-{ticket_number}",
            category=category,
            topic=f"{interaction.user} tarafından açılan ticket",
            overwrites=overwrites,
        )
        embed = ticket_welcome(channel, interaction.user)
        await channel.send(embed=embed, view=TicketManageView())
        await interaction.followup.send(
            f"✅ Ticket açıldı: {channel.mention}",
            ephemeral=True,
        )
    except (discord.HTTPException, RuntimeError) as error:
        print(f"Ticket oluşturma hatası: {error}")
        await interaction.followup.send(
            "Ticket açılamadı. Botun kanal oluşturma ve rol yönetme yetkilerini kontrol et.",
            ephemeral=True,
        )


@bot.event
async def on_ready() -> None:
    print(f"{bot.user} olarak giriş yapıldı.")
    await bot.change_presence(
        activity=discord.Activity(
            type=discord.ActivityType.watching,
            name=f"{PREFIX}help | Moderasyon",
        )
    )
    bot.add_view(TicketPanelView())
    bot.add_view(TicketManageView())
    try:
        await ensure_ticket_panel()
    except (discord.HTTPException, RuntimeError) as error:
        print(f"Ticket paneli oluşturulamadı: {error}")


@bot.event
async def on_message(message: discord.Message) -> None:
    if message.author.bot or message.guild is None:
        return

    if not message.content.startswith(PREFIX):
        if message.channel.id == REGISTER_CHANNEL_ID:
            if PROTECTED_ROLE_ID in [role.id for role in message.author.roles]:
                return
            nickname = format_name(message.content)
            if not nickname or len(nickname) > 32:
                await message.reply("İsim 1-32 karakter arasında olmalı.")
                return
            try:
                await message.author.edit(
                    nick=nickname,
                    reason="Kayıt kanalından otomatik kayıt",
                )
                await message.reply(f"✅ İsmin **{nickname}** olarak ayarlandı.")
            except discord.HTTPException as error:
                print(f"Otomatik kayıt hatası: {error}")
                await message.reply(
                    "İsim ayarlanamadı. Botun **Üyeleri Yönet** yetkisi olduğundan emin ol."
                )
        return

    content = message.content[len(PREFIX):].strip()
    if not content:
        return
    command_name, *args = content.split()
    command_name = command_name.lower()

    try:
        await run_command(message, command_name, args)
    except discord.HTTPException as error:
        print(f"Komut hatası ({command_name}): {error}")
        await message.reply("Komut çalıştırılırken bir hata oluştu.")


async def run_command(
    message: discord.Message, command_name: str, args: list[str]
) -> None:
    member = message.author
    permissions = member.guild_permissions

    if command_name == "help":
        embed = discord.Embed(
            title="Komut Listesi",
            description=f"Önek: `{PREFIX}`",
            color=discord.Color.blurple(),
        )
        embed.add_field(
            name="Moderasyon",
            value="`ban` `kick` `mute` `unmute` `warn` `warnings` `clear` `lock` `unlock` `slowmode` `erişimver`",
        )
        embed.add_field(
            name="Bilgi",
            value="`ping` `serverinfo` `userinfo` `avatar` `kurucu` `help`",
        )
        embed.add_field(
            name="Kullanım",
            value="`.ban @uye [sebep]` · `.kick @uye [sebep]` · `.mute @uye 10m [sebep]` · `.clear 10`",
        )
        await message.reply(embed=embed)
        return

    if command_name == "ping":
        await message.reply(f"Pong! {round(bot.latency * 1000)}ms")
        return

    if command_name == "erişimver":
        if ACCESS_COMMAND_ROLE_ID not in [role.id for role in member.roles]:
            await message.reply("Bu komutu yalnızca yetkili rol kullanabilir.")
            return
        if message.reference is None or message.reference.message_id is None:
            await message.reply("Bir mesajı yanıtlayıp `.erişimver` yaz.")
            return
        role = message.guild.get_role(ACCESS_ROLE_ID)
        if role is None:
            await message.reply(
                "Erişim rolü bulunamadı. `.env` içindeki `ACCESS_ROLE_ID` değerini kontrol et."
            )
            return
        referenced = await message.channel.fetch_message(
            message.reference.message_id
        )
        target = await message.guild.fetch_member(referenced.author.id)
        if target.bot:
            await message.reply("Botlara erişim rolü verilemez.")
            return
        if role in target.roles:
            await message.reply(f"**{target}** zaten erişim rolüne sahip.")
            return
        await target.add_roles(role, reason=".erişimver komutu")
        await message.reply(f"✅ **{target}** erişim rolünü aldı.")
        return

    if command_name in {"ban", "kick", "mute", "unmute", "warn", "warnings"}:
        target = await get_member(message)
        if target is None:
            await message.reply("Üyeyi etiketle veya ID yaz.")
            return

        if command_name == "ban":
            if not permissions.ban_members:
                await message.reply("Ban yetkin yok.")
                return
            if not can_moderate(message, target):
                await message.reply("Bu üyeyi banlayamazsın.")
                return
            await target.ban(
                reason=get_reason(args[1:]),
                delete_message_days=1,
            )
            await message.reply(
                f"✅ **{target}** banlandı. Sebep: {get_reason(args[1:])}"
            )
            return

        if command_name == "kick":
            if not permissions.kick_members:
                await message.reply("Kick yetkin yok.")
                return
            if not can_moderate(message, target):
                await message.reply("Bu üyeyi atamazsın.")
                return
            await target.kick(reason=get_reason(args[1:]))
            await message.reply(
                f"✅ **{target}** atıldı. Sebep: {get_reason(args[1:])}"
            )
            return

        if command_name == "mute":
            if not permissions.moderate_members:
                await message.reply("Üyeleri susturma yetkin yok.")
                return
            if not can_moderate(message, target):
                await message.reply("Bu üyeyi susturamazsın.")
                return
            seconds = parse_duration(args[1] if len(args) > 1 else None)
            if seconds is None or seconds > 2419200:
                await message.reply(
                    "Süreyi örnek gibi yaz: `10m`, `2h`, `1d` (en fazla 28 gün)."
                )
                return
            reason = get_reason(args[2:])
            await target.timeout(
                timedelta(seconds=seconds),
                reason=reason,
            )
            await message.reply(
                f"🔇 **{target}** {format_duration(seconds)} susturuldu. Sebep: {reason}"
            )
            return

        if command_name == "unmute":
            if not permissions.moderate_members:
                await message.reply("Üyeleri susturma yetkin yok.")
                return
            if not can_moderate(message, target):
                await message.reply("Bu üyenin susturmasını kaldıramazsın.")
                return
            await target.timeout(None, reason="Susturma kaldırıldı")
            await message.reply(f"🔊 **{target}** susturması kaldırıldı.")
            return

        if command_name == "warn":
            if not permissions.moderate_members:
                await message.reply("Uyarı verme yetkin yok.")
                return
            if not can_moderate(message, target):
                await message.reply("Bu üyeyi uyaramazsın.")
                return
            warnings = read_json(WARNINGS_FILE, {})
            warnings.setdefault(str(target.id), []).append(
                {
                    "moderator": str(message.author),
                    "reason": get_reason(args[1:]),
                    "date": datetime.now(timezone.utc).isoformat(),
                }
            )
            write_json(WARNINGS_FILE, warnings)
            await message.reply(f"⚠️ **{target}** uyarıldı.")
            return

        if command_name == "warnings":
            warnings = read_json(WARNINGS_FILE, {}).get(str(target.id), [])
            if not warnings:
                await message.reply("Bu üyenin uyarısı yok.")
                return
            lines = [
                f"{index}. {item['reason']} — {item['moderator']}"
                for index, item in enumerate(warnings[-10:], 1)
            ]
            await message.reply(
                f"**{target}** uyarıları:\n" + "\n".join(lines)
            )
            return

    if command_name == "clear":
        if not permissions.manage_messages:
            await message.reply("Mesaj silme yetkin yok.")
            return
        try:
            amount = int(args[0])
        except (IndexError, ValueError):
            await message.reply("1 ile 100 arasında bir sayı yaz.")
            return
        if amount < 1 or amount > 100:
            await message.reply("1 ile 100 arasında bir sayı yaz.")
            return
        await message.channel.purge(limit=amount)
        reply = await message.channel.send(f"🧹 {amount} mesaj silindi.")
        await asyncio.sleep(3)
        await reply.delete()
        return

    if command_name in {"lock", "unlock"}:
        if not permissions.manage_channels:
            await message.reply("Kanalları yönetme yetkin yok.")
            return
        overwrite = discord.PermissionOverwrite(
            send_messages=False if command_name == "lock" else None
        )
        await message.channel.set_permissions(
            message.guild.default_role,
            overwrite=overwrite,
        )
        await message.reply(
            "🔒 Kanal kilitlendi."
            if command_name == "lock"
            else "🔓 Kanal kilidi kaldırıldı."
        )
        return

    if command_name == "slowmode":
        if not permissions.manage_channels:
            await message.reply("Kanalları yönetme yetkin yok.")
            return
        try:
            seconds = int(args[0])
        except (IndexError, ValueError):
            await message.reply("0 ile 21600 saniye arasında bir değer yaz.")
            return
        if seconds < 0 or seconds > 21600:
            await message.reply("0 ile 21600 saniye arasında bir değer yaz.")
            return
        await message.channel.edit(slowmode_delay=seconds)
        await message.reply(f"🐌 Yavaş mod: {seconds} saniye.")
        return

    if command_name == "serverinfo":
        guild = message.guild
        embed = discord.Embed(title=guild.name, color=discord.Color.blurple())
        embed.add_field(name="Sunucu ID", value=str(guild.id), inline=True)
        embed.add_field(name="Üye Sayısı", value=str(guild.member_count), inline=True)
        embed.add_field(name="Kurucu", value=f"<@{guild.owner_id}>", inline=True)
        await message.reply(embed=embed)
        return

    if command_name == "kurucu":
        owner = await message.guild.fetch_member(message.guild.owner_id)
        embed = discord.Embed(
            title="Sunucu Kurucusu",
            color=owner.color,
        )
        embed.set_thumbnail(url=owner.display_avatar.url)
        embed.add_field(name="Kullanıcı", value=str(owner), inline=True)
        embed.add_field(name="Kullanıcı ID", value=str(owner.id), inline=True)
        embed.add_field(name="Etiket", value=owner.mention, inline=False)
        await message.reply(embed=embed)
        return

    if command_name in {"userinfo", "avatar"}:
        target = await get_member(message)
        if target is None:
            target = member
        if command_name == "avatar":
            await message.reply(target.display_avatar.url)
            return
        embed = discord.Embed(title=str(target), color=target.color)
        embed.set_thumbnail(url=target.display_avatar.url)
        embed.add_field(name="Kullanıcı ID", value=str(target.id), inline=True)
        embed.add_field(
            name="Hesap Oluşturma",
            value=f"<t:{int(target.created_at.timestamp())}:R>",
            inline=True,
        )
        embed.add_field(
            name="Sunucuya Katılma",
            value=f"<t:{int(target.joined_at.timestamp())}:R>",
            inline=True,
        )
        await message.reply(embed=embed)
        return


bot.run(TOKEN)
