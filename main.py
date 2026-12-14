import discord
from discord import app_commands
from discord.ext import commands
from datetime import datetime
import os
import psycopg2
import aiohttp
import time
import re
import html

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

# ==========================================================
#               KONFIGURACJA ID (ZIELONA GÓRA RP)
# ==========================================================
ALLOWED_GUILD_ID = int(os.getenv("GUILD_ID", 0))

ID_KANAL_URZAD = 1581674531280650391
ID_KANAL_REJESTRACJA = 1579187065814388966
ID_KANAL_WERYFIKACJA = 1582072784022937691
ID_ROLA_ZWERYFIKOWANY = 1582073368725823501
ID_KANAL_DOWOD_LOG = 1579187065814388965
ID_KANAL_ADMIN_USUN = 1582073746553049220
ID_ROLA_POSTAC_1 = 1579187063599792299
ID_ROLA_POSTAC_2 = 1579187063599792298
ID_KANAL_POJAZD_LOG = 1579187065814388966
ID_ROLA_MANDAT = 1579187063813570668
ID_KANAL_MANDAT = 1579187066535936030
ID_KANAL_WYROK = 1579187066116247561
ID_ROLA_BAN = 1579187063918694432
ID_KANAL_BAN = 1579187067173208103

ROBLOX_HEADERS = {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}
pending_vehicle_images = {}

def get_db_conn(): return psycopg2.connect(os.getenv("DATABASE_URL"))

def init_db():
    conn = get_db_conn(); cur = conn.cursor()
    cur.execute('CREATE TABLE IF NOT EXISTS characters (id SERIAL PRIMARY KEY, user_id BIGINT, name TEXT, roblox TEXT, origin TEXT, age TEXT, dreams TEXT)')
    cur.execute('CREATE TABLE IF NOT EXISTS vehicles (id SERIAL PRIMARY KEY, char_id INTEGER REFERENCES characters(id) ON DELETE CASCADE, brand TEXT, plate TEXT, color TEXT, image_url TEXT)')
    cur.execute('CREATE TABLE IF NOT EXISTS verified_users (user_id BIGINT PRIMARY KEY, roblox_nick TEXT)')
    conn.commit(); cur.close(); conn.close()

async def get_roblox_user_info(roblox_input):
    async with aiohttp.ClientSession() as session:
        clean = str(roblox_input).replace("@", "").strip()
        async with session.post("https://users.roblox.com/v1/usernames/users", json={"usernames": [clean]}) as r:
            data = await r.json()
            if "data" in data and data["data"]:
                uid = data["data"][0]["id"]
                async with session.get(f"https://thumbnails.roblox.com/v1/users/avatar-headshot?userIds={uid}&size=150x150&format=Png") as r2:
                    t = await r2.json()
                    av = t["data"][0]["imageUrl"] if t.get("data") else None
                    return uid, data["data"][0]["name"], av
    return None, None, None

class MyBot(commands.Bot):
    def __init__(self): super().__init__(command_prefix="!", intents=discord.Intents.all())
    async def setup_hook(self):
        init_db()
        self.add_view(VerificationInitView())
        self.add_view(UrzadView())
        self.add_view(RejestracjaView())

bot = MyBot()

@bot.command(name="sync")
@commands.has_permissions(administrator=True)
async def sync(ctx):
    bot.tree.clear_commands(guild=None)
    bot.tree.copy_global_to(guild=ctx.guild)
    await bot.tree.sync(guild=ctx.guild)
    await ctx.send("✅ Zsynchronizowano komendy!")

# --- WERYFIKACJA ---
class VerificationInitView(discord.ui.View):
    def __init__(self): super().__init__(timeout=None)
    @discord.ui.button(label="Weryfikuj się", style=discord.ButtonStyle.success, custom_id="v_start")
    async def v(self, i, b):
        class NM(discord.ui.Modal, title="Weryfikacja"):
            n = discord.ui.TextInput(label="Nick Roblox (z @)")
            async def on_submit(self, mi):
                uid, nick, av = await get_roblox_user_info(self.n.value)
                if not uid: return await mi.response.send_message("Nie znaleziono.", ephemeral=True)
                e = discord.Embed(title="Potwierdź profil", description=f"Nick: {nick}")
                if av: e.set_thumbnail(url=av)
                await mi.response.send_message(embed=e, view=RobloxConfirmView(uid, nick), ephemeral=True)
        await i.response.send_modal(NM())

class RobloxConfirmView(discord.ui.View):
    def __init__(self, uid, nick): super().__init__(timeout=60); self.uid=uid; self.nick=nick
    @discord.ui.button(label="Tak, to mój profil", style=discord.ButtonStyle.success)
    async def c(self, i, b):
        role = i.guild.get_role(ID_ROLA_ZWERYFIKOWANY)
        await i.user.add_roles(role)
        conn = get_db_conn(); cur = conn.cursor()
        cur.execute("INSERT INTO verified_users VALUES (%s, %s) ON CONFLICT (user_id) DO UPDATE SET roblox_nick = %s", (i.user.id, self.nick, self.nick))
        conn.commit(); cur.close(); conn.close()
        await i.response.edit_message(content="✅ Zweryfikowano!", embed=None, view=None)

# --- URZĄD ---
class UrzadView(discord.ui.View):
    def __init__(self): super().__init__(timeout=None)
    @discord.ui.button(label="Wyrób dowód", style=discord.ButtonStyle.success, custom_id="u_wyrob")
    async def wyrob(self, i, b):
        class CM(discord.ui.Modal, title="Tworzenie Postaci"):
            im = discord.ui.TextInput(label="Imię i Nazwisko"); po = discord.ui.TextInput(label="Pochodzenie"); wi = discord.ui.TextInput(label="Wiek"); ma = discord.ui.TextInput(label="Marzenia", style=discord.TextStyle.paragraph)
            async def on_submit(self, mi):
                c = get_db_conn(); cu = c.cursor()
                cu.execute("SELECT roblox_nick FROM verified_users WHERE user_id=%s", (mi.user.id,))
                res = cu.fetchone()
                if not res: return await mi.response.send_message("❌ Najpierw weryfikacja!", ephemeral=True)
                cu.execute("INSERT INTO characters (user_id, name, roblox, origin, age, dreams) VALUES (%s,%s,%s,%s,%s,%s)", (mi.user.id, self.im.value, res[0], self.po.value, self.wi.value, self.ma.value))
                c.commit(); cu.close(); c.close(); await mi.response.send_message("✅ Postać stworzona!", ephemeral=True)
        await i.response.send_modal(CM())
    @discord.ui.button(label="Moje dane", style=discord.ButtonStyle.secondary, custom_id="u_dane")
    async def dane(self, i, b):
        conn = get_db_conn(); cur = conn.cursor()
        cur.execute("SELECT name, roblox, age FROM characters WHERE user_id = %s", (i.user.id,))
        rows = cur.fetchall(); cur.close(); conn.close()
        if not rows: return await i.response.send_message("❌ Nie masz postaci.", ephemeral=True)
        e = discord.Embed(title="Twoje postacie", color=discord.Color.blue())
        for r in rows: e.add_field(name=r[0], value=f"Roblox: {r[1]} | Wiek: {r[2]}")
        await i.response.send_message(embed=e, ephemeral=True)

# --- REJESTRACJA POJAZDÓW ---
class RejestracjaView(discord.ui.View):
    def __init__(self): super().__init__(timeout=None)
    @discord.ui.button(label="Zarejestruj", style=discord.ButtonStyle.success, custom_id="r_reg")
    async def reg(self, i, b):
        class RM(discord.ui.Modal, title="Dane pojazdu"):
            ma = discord.ui.TextInput(label="Marka"); mo = discord.ui.TextInput(label="Model"); ko = discord.ui.TextInput(label="Kolor"); ta = discord.ui.TextInput(label="Tablice")
            async def on_submit(self, vi):
                pending_vehicle_images[vi.user.id] = {"ma": self.ma.value, "mo": self.mo.value, "ko": self.ko.value, "ta": self.ta.value.upper()}
                await vi.response.send_message("✅ Formularz zapisany. Teraz wyślij zdjęcie pojazdu jako plik w załączniku.", ephemeral=True)
        await i.response.send_modal(RM())

@bot.tree.command(name="dodaj_zdjecie")
async def dodaj_zdjecie(i: discord.Interaction, plik: discord.Attachment):
    data = pending_vehicle_images.get(i.user.id)
    if not data: return await i.response.send_message("❌ Najpierw formularz!", ephemeral=True)
    conn = get_db_conn(); cur = conn.cursor()
    cur.execute("SELECT id FROM characters WHERE user_id=%s ORDER BY id DESC LIMIT 1", (i.user.id,))
    char = cur.fetchone()
    cur.execute("INSERT INTO vehicles (char_id, brand, plate, color, image_url) VALUES (%s,%s,%s,%s,%s)", (char[0], f"{data['ma']} {data['mo']}", data['ta'], data['ko'], plik.url))
    conn.commit(); cur.close(); conn.close()
    await i.response.send_message("✅ Pojazd zarejestrowany!", ephemeral=True)
    del pending_vehicle_images[i.user.id]

# --- KOMENDY ADMINISTRACYJNE I INNE ---
@bot.tree.command(name="mandat")
async def mandat(i: discord.Interaction, o: discord.Member, kwota: int, powod: str):
    if i.guild.get_role(ID_ROLA_MANDAT) not in i.user.roles: return await i.response.send_message("Brak uprawnień.", ephemeral=True)
    e = discord.Embed(title="🚨 MANDAT", color=discord.Color.red())
    e.add_field(name="Kwota", value=f"{kwota} ZŁ"); e.add_field(name="Powód", value=powod)
    await i.guild.get_channel(ID_KANAL_MANDAT).send(content=o.mention, embed=e)
    await i.response.send_message("✅ Wystawiono.", ephemeral=True)

@bot.tree.command(name="wyrok")
async def wyrok(i: discord.Interaction, o: discord.Member, miesiace: int, zarzuty: str):
    if i.guild.get_role(ID_ROLA_MANDAT) not in i.user.roles: return await i.response.send_message("Brak uprawnień.", ephemeral=True)
    e = discord.Embed(title="⚖️ WYROK SĄDOWY", color=discord.Color.dark_red())
    e.add_field(name="Odsiadka", value=f"{miesiace} mies."); e.add_field(name="Zarzuty", value=zarzuty)
    await i.guild.get_channel(ID_KANAL_WYROK).send(content=o.mention, embed=e)
    await i.response.send_message("✅ Wyrok wystawiony.", ephemeral=True)

@bot.tree.command(name="ban")
async def ban(i: discord.Interaction, nick: str, powod: str, czas: str):
    if i.guild.get_role(ID_ROLA_BAN) not in i.user.roles: return await i.response.send_message("Brak uprawnień.", ephemeral=True)
    e = discord.Embed(title="🔨 BAN", color=discord.Color.purple())
    e.add_field(name="Nick", value=nick); e.add_field(name="Powód", value=powod); e.add_field(name="Czas", value=czas)
    await i.guild.get_channel(ID_KANAL_BAN).send(embed=e)
    await i.response.send_message("✅ Ban zarejestrowany.", ephemeral=True)

@bot.event
async def on_ready():
    await bot.change_presence(activity=discord.CustomActivity(name="Zielona Góra RP"))
    print(f"✅ BOT ONLINE: {bot.user}")

bot.run(os.getenv("DISCORD") or os.getenv("TOKEN"))
