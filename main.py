import discord
from discord import app_commands
from discord.ext import commands
from datetime import datetime
import os
import psycopg2
import aiohttp
import time
import random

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

ID_ROLA_RP = 1579187063989731441
ID_KANAL_RP = 1579187065969451089
GIF_START_RP = "https://cdn.discordapp.com/attachments/1436747265963327710/1582747003400618136/standard_19.gif?ex=6b23df83&is=6b228e03&hm=9c9943770fd8af9ba5b0f88e8c20b3ea57721053afe9df4f1a361d9dfc87b936&"
GIF_END_RP = "https://cdn.discordapp.com/attachments/1436747265963327710/1582746988699455568/standard_20.gif?ex=6b23df80&is=6b228e00&hm=c7df5b1f581cd087687581bf2a1f68caf9bb7897899a34b46c9ebd93d16c1c86&"

ID_KANAL_TRY = 1521465723887816796

ID_ROLA_WARN = 1505624602104172706
ID_KANAL_WARN_LOG = 1505624606831022157
ID_KANAL_BAN_LISTA = 1571443333992284170

ID_ROLA_ADMINISTRATOR_BAZA = 1582026922890764319
ID_KANAL_NOTIF = 1579187068314190001

# Hierarchia rang administracyjnych (od najniższej do najwyższej)
ADMIN_RANKS = [
    1579187063889330230, # Trail Support
    1579187063889330231, # Support
    1579187063889330232, # Head Support
    1579187063889330235, # Trial moderator
    1579187063889330236, # Moderator
    1579187063918694430, # Head Moderator
    1579187063918694433, # Trial Administrator
    1579187063918694434, # Administrator
    1579187063918694436  # Head Administrator
]

PLUS_ROLES = [
    1579187063595737094, # 1 plus
    1579187063595737093, # 2 plus
    1579187063595737092  # 3 plus
]

MINUS_ROLES = [
    1579187063595737090, # 1 minus
    1579187063595737089, # 2 minus
    1579187063595737088  # 3 minus
]

ROBLOX_HEADERS = {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}
pending_vehicle_images = {}

def get_db_conn():
    return psycopg2.connect(os.getenv("DATABASE_URL"))

def init_db():
    for _ in range(5):
        try:
            conn = get_db_conn(); cur = conn.cursor()
            cur.execute('''CREATE TABLE IF NOT EXISTS characters (id SERIAL PRIMARY KEY, user_id BIGINT, name TEXT, roblox TEXT, origin TEXT, age TEXT, dreams TEXT)''')
            cur.execute('''CREATE TABLE IF NOT EXISTS vehicles (id SERIAL PRIMARY KEY, char_id INTEGER REFERENCES characters(id) ON DELETE CASCADE, brand TEXT, plate TEXT, color TEXT, image_url TEXT)''')
            cur.execute('''CREATE TABLE IF NOT EXISTS verified_users (user_id BIGINT PRIMARY KEY, roblox_nick TEXT)''')
            cur.execute("CREATE TABLE IF NOT EXISTS rp_state (id INT PRIMARY KEY, active BOOLEAN); INSERT INTO rp_state (id, active) VALUES (1, FALSE) ON CONFLICT DO NOTHING")
            cur.execute("CREATE TABLE IF NOT EXISTS user_warns (user_id BIGINT PRIMARY KEY, count INT DEFAULT 0)")
            conn.commit(); cur.close(); conn.close()
            print("✅ Baza danych połączona.")
            return True
        except Exception as e:
            print(f"⚠️ Czekam na bazę danych PostgreSQL... Błąd: {e}")
            time.sleep(5)
    return False

async def get_roblox_user_info(roblox_input):
    clean_nick = str(roblox_input).replace("@", "").strip()
    async with aiohttp.ClientSession(headers=ROBLOX_HEADERS) as session:
        user_id = None
        if clean_nick.isdigit():
            user_id = int(clean_nick)
        else:
            async with session.post("https://users.roblox.com/v1/usernames/users", json={"usernames": [clean_nick], "excludeBannedUsers": False}) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    if "data" in data and len(data["data"]) > 0:
                        user_id = data["data"][0]["id"]
                        clean_nick = data["data"][0]["name"]
        if not user_id: return None, None, None
        async with session.get(f"https://thumbnails.roblox.com/v1/users/avatar-headshot?userIds={user_id}&size=150x150&format=Png") as resp:
            thumb = await resp.json()
            avatar_url = thumb["data"][0]["imageUrl"] if thumb.get("data") else None
        return user_id, clean_nick, avatar_url

async def update_character_roles(member: discord.Member):
    conn = get_db_conn(); cur = conn.cursor()
    cur.execute("SELECT count(*) FROM characters WHERE user_id = %s", (member.id,))
    count = cur.fetchone()[0]; cur.close(); conn.close()
    r1, r2 = member.guild.get_role(ID_ROLA_POSTAC_1), member.guild.get_role(ID_ROLA_POSTAC_2)
    try:
        if count >= 1 and r1: await member.add_roles(r1)
        if count >= 2 and r2: await member.add_roles(r2)
    except: pass

def is_allowed_guild(interaction: discord.Interaction):
    if ALLOWED_GUILD_ID == 0:
        return True
    return interaction.guild_id == ALLOWED_GUILD_ID

# Helpery do Plusów i Minusów oraz Awansów i Degradacji
def get_plus_minus_value(member: discord.Member):
    for idx, r_id in enumerate(MINUS_ROLES):
        if member.get_role(r_id):
            return -(idx + 1)
    for idx, r_id in enumerate(PLUS_ROLES):
        if member.get_role(r_id):
            return idx + 1
    return 0

async def set_plus_minus_value(member: discord.Member, value: int):
    to_remove = []
    for r_id in PLUS_ROLES + MINUS_ROLES:
        role = member.guild.get_role(r_id)
        if role and role in member.roles:
            to_remove.append(role)
    if to_remove:
        await member.remove_roles(*to_remove)
    
    if value != 0:
        if value > 0:
            target_role_id = PLUS_ROLES[value - 1]
        else:
            target_role_id = MINUS_ROLES[abs(value) - 1]
        role = member.guild.get_role(target_role_id)
        if role:
            await member.add_roles(role)

async def promote_member(interaction: discord.Interaction, member: discord.Member):
    current_idx = -1
    for idx, r_id in enumerate(ADMIN_RANKS):
        if member.get_role(r_id):
            current_idx = idx
    
    if current_idx == -1:
        return False, "Obywatel nie posiada ról z hierarchii administracji!"
    
    if current_idx == len(ADMIN_RANKS) - 1:
        return False, f"Obywatel ma już najwyższą rangę ({member.guild.get_role(ADMIN_RANKS[-1]).name})!"
    
    old_role_id = ADMIN_RANKS[current_idx]
    new_role_id = ADMIN_RANKS[current_idx + 1]
    
    old_role = member.guild.get_role(old_role_id)
    new_role = member.guild.get_role(new_role_id)
    
    if old_role and old_role in member.roles:
        await member.remove_roles(old_role)
    if new_role:
        await member.add_roles(new_role)
        
    return True, f"Obywatel {member.mention} został awansowany z **{old_role.name if old_role else 'Brak'}** na **{new_role.name}**!"

async def demote_member(interaction: discord.Interaction, member: discord.Member, triggered_by_minus=False):
    current_idx = -1
    for idx, r_id in enumerate(ADMIN_RANKS):
        if member.get_role(r_id):
            current_idx = idx
            
    if current_idx == -1:
        return False, "Obywatel nie posiada ról z hierarchii administracji!"
        
    if current_idx == 0:
        trail_support_role = member.guild.get_role(ADMIN_RANKS[0])
        base_admin_role = member.guild.get_role(ID_ROLA_ADMINISTRATOR_BAZA)
        
        roles_to_remove = []
        if trail_support_role and trail_support_role in member.roles:
            roles_to_remove.append(trail_support_role)
        if base_admin_role and base_admin_role in member.roles:
            roles_to_remove.append(base_admin_role)
            
        if roles_to_remove:
            await member.remove_roles(*roles_to_remove)
            
        channel = member.guild.get_channel(ID_KANAL_NOTIF)
        if channel:
            await channel.send(f"⚠️ **Usunięcie z Administracji**\nAdministrator {member.mention} otrzymał 3 minusy i został pozbawiony roli administracyjnej!")
            
        return True, f"Obywatel {member.mention} został usunięty z administracji z powodu zbyt dużej ilości minusów lub degradacji poniżej rangi Trial Support!"
        
    old_role_id = ADMIN_RANKS[current_idx]
    new_role_id = ADMIN_RANKS[current_idx - 1]
    
    old_role = member.guild.get_role(old_role_id)
    new_role = member.guild.get_role(new_role_id)
    
    if old_role and old_role in member.roles:
        await member.remove_roles(old_role)
    if new_role:
        await member.add_roles(new_role)
        
    return True, f"Obywatel {member.mention} został zdegradowany z **{old_role.name if old_role else 'Brak'}** do rangi **{new_role.name}**!"

# ==========================================================
#                   WIDOKI I PANELE
# ==========================================================

class RobloxConfirmView(discord.ui.View):
    def __init__(self, user_id: int, clean_nick: str, avatar_url: str):
        super().__init__(timeout=300); self.uid = user_id; self.nick = clean_nick; self.av = avatar_url

    @discord.ui.button(label="Tak, to mój profil", style=discord.ButtonStyle.success, emoji="✅")
    async def confirm(self, interaction: discord.Interaction, button: discord.ui.Button):
        role = interaction.guild.get_role(ID_ROLA_ZWERYFIKOWANY)
        if role: await interaction.user.add_roles(role)
        conn = get_db_conn(); cur = conn.cursor()
        cur.execute("INSERT INTO verified_users (user_id, roblox_nick) VALUES (%s, %s) ON CONFLICT (user_id) DO UPDATE SET roblox_nick = %s", (interaction.user.id, self.nick, self.nick))
        conn.commit(); cur.close(); conn.close()
        await interaction.response.edit_message(content=f"✅ Powiązano profil: **{self.nick}**.", embed=None, view=None)

    @discord.ui.button(label="To nie ja / Wybieram inny", style=discord.ButtonStyle.danger, emoji="❌")
    async def retry(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(RobloxNickModal())

class RobloxNickModal(discord.ui.Modal, title="Weryfikacja Konta Roblox"):
    nick = discord.ui.TextInput(label="Nick Roblox (z @)", placeholder="@Nick")
    async def on_submit(self, i: discord.Interaction):
        uid, nick, av = await get_roblox_user_info(self.nick.value)
        if not uid: return await i.response.send_message("❌ Nie znaleziono profilu!", ephemeral=True)
        e = discord.Embed(title="Czy to Twój profil?", description=f"Nick: **{nick}**\nID: `{uid}`", color=discord.Color.blue())
        if av: e.set_thumbnail(url=av)
        await i.response.send_message(embed=e, view=RobloxConfirmView(uid, nick, av), ephemeral=True)

class VerificationInitView(discord.ui.View):
    def __init__(self): super().__init__(timeout=None)
    @discord.ui.button(label="Weryfikuj się", style=discord.ButtonStyle.success, emoji="🛡️", custom_id="v_start")
    async def verify(self, i: discord.Interaction, b: discord.ui.Button):
        await i.response.send_modal(RobloxNickModal())

class UrzadView(discord.ui.View):
    def __init__(self): super().__init__(timeout=None)
    @discord.ui.button(label="Wyrób dowód", style=discord.ButtonStyle.success, emoji="🪪", custom_id="u_wyrob")
    async def wyrob(self, i: discord.Interaction, b: discord.ui.Button):
        if i.guild.get_role(ID_ROLA_ZWERYFIKOWANY) not in i.user.roles:
            return await i.response.send_message("❌ Najpierw przejdź weryfikację!", ephemeral=True)
        conn = get_db_conn(); cur = conn.cursor()
        cur.execute("SELECT count(*) FROM characters WHERE user_id = %s", (i.user.id,))
        if cur.fetchone()[0] >= 2: return await i.response.send_message("❌ Masz już 2 postacie!", ephemeral=True)
        cur.close(); conn.close()
        
        class CreateModal(discord.ui.Modal, title="Urzędowy Wniosek o Dowód"):
            imie = discord.ui.TextInput(label="Imię i Nazwisko")
            poch = discord.ui.TextInput(label="Pochodzenie")
            wiek = discord.ui.TextInput(label="Wiek postaci")
            cechy = discord.ui.TextInput(label="Marzenia i Cechy", style=discord.TextStyle.paragraph)

            async def on_submit(self, mi: discord.Interaction):
                await mi.response.defer(ephemeral=True)
                try:
                    c = get_db_conn(); cu = c.cursor()
                    cu.execute("SELECT count(*) FROM characters WHERE user_id = %s", (mi.user.id,))
                    if cu.fetchone()[0] >= 2:
                        cu.close(); c.close()
                        return await mi.followup.send("❌ Masz już limit 2 postaci!", ephemeral=True)
                    
                    cu.execute("SELECT roblox_nick FROM verified_users WHERE user_id = %s", (mi.user.id,))
                    res = cu.fetchone()
                    if not res: 
                        cu.close(); c.close()
                        return await mi.followup.send("❌ Najpierw zweryfikuj konto Roblox!", ephemeral=True)
                    
                    r_nick = res[0]
                    cu.execute("INSERT INTO characters (user_id, name, roblox, origin, age, dreams) VALUES (%s,%s,%s,%s,%s,%s)", (mi.user.id, self.imie.value, r_nick, self.poch.value, self.wiek.value, self.cechy.value))
                    c.commit(); cu.close(); c.close()
                    await update_character_roles(mi.user)
                    
                    _, _, avatar_url = await get_roblox_user_info(r_nick)
                    
                    log = mi.guild.get_channel(ID_KANAL_DOWOD_LOG)
                    if log:
                        le = discord.Embed(title="🪪 Nowy Dowód Tożsamości", color=discord.Color.blue(), timestamp=datetime.now())
                        le.add_field(name="Obywatel", value=mi.user.mention, inline=False)
                        le.add_field(name="Imię i nazwisko", value=self.imie.value, inline=True)
                        le.add_field(name="Nick Roblox", value=r_nick, inline=True)
                        le.add_field(name="Pochodzenie", value=self.poch.value, inline=True)
                        le.add_field(name="Wiek", value=self.wiek.value, inline=False)
                        le.add_field(name="Marzenia", value=self.cechy.value, inline=False)
                        le.set_footer(text="Urząd Miasta • Zielona Góra RP")
                        if avatar_url:
                            le.set_thumbnail(url=avatar_url)
                        await log.send(embed=le)
                    await mi.followup.send("✅ Pomyślnie utworzono postać!", ephemeral=True)
                except Exception as e:
                    await mi.followup.send(f"❌ Wystąpił błąd w urzędzie: {e}", ephemeral=True)
        await i.response.send_modal(CreateModal())

    @discord.ui.button(label="Moje dane", style=discord.ButtonStyle.secondary, emoji="📋", custom_id="u_dane")
    async def moje_dane(self, i: discord.Interaction, b: discord.ui.Button):
        conn = get_db_conn(); cur = conn.cursor()
        cur.execute("SELECT name, roblox, age FROM characters WHERE user_id = %s", (i.user.id,))
        rows = cur.fetchall(); cur.close(); conn.close()
        if not rows: return await i.response.send_message("❌ Nie masz wyrobionego dowodu.", ephemeral=True)
        e = discord.Embed(title="📋 Twoje Dane Postaci", color=discord.Color.blue())
        for r in rows: e.add_field(name=f"👤 {r[0]}", value=f"Nick Roblox: `{r[1]}` | Wiek: {r[2]}", inline=False)
        await i.response.send_message(embed=e, ephemeral=True)

class RejestracjaView(discord.ui.View):
    def __init__(self): super().__init__(timeout=None)

    @discord.ui.button(label="Zarejestruj pojazd", style=discord.ButtonStyle.success, emoji="🚗", custom_id="r_reg")
    async def reg(self, i: discord.Interaction, b: discord.ui.Button):
        conn = get_db_conn(); cur = conn.cursor()
        cur.execute("SELECT id, name FROM characters WHERE user_id = %s", (i.user.id,))
        chars = cur.fetchall(); cur.close(); conn.close()
        if not chars: return await i.response.send_message("❌ Najpierw stwórz postać w urzędzie!", ephemeral=True)

        class SelectChar(discord.ui.Select):
            def __init__(self, options): super().__init__(placeholder="Dla której postaci auto?", options=options)
            async def callback(self, si: discord.Interaction):
                cid, cn = self.values[0].split("|")
                class VehModal(discord.ui.Modal, title="Formularz Rejestracji"):
                    ma = discord.ui.TextInput(label="Marka i Model")
                    ko = discord.ui.TextInput(label="Kolor pojazdu")
                    ta = discord.ui.TextInput(label="Tablice Rejestracyjne")
                    async def on_submit(self, vi: discord.Interaction):
                        pending_vehicle_images[vi.user.id] = {"cid": int(cid), "ma": self.ma.value, "ko": self.ko.value, "ta": self.ta.value.upper(), "owner": cn}
                        await vi.response.send_message("✅ Formularz zapisany. Teraz użyj komendy `/dodaj_zdjecie` i wybierz plik zdjęcia z urządzenia.", ephemeral=True)
                await si.response.send_modal(VehModal())
        v = discord.ui.View(); v.add_item(SelectChar([discord.SelectOption(label=r[1], value=f"{r[0]}|{r[1]}") for r in chars]))
        await i.response.send_message("Wybierz tożsamość:", view=v, ephemeral=True)

class AdminDeleteView(discord.ui.View):
    def __init__(self, user_id, char_id, char_name):
        super().__init__(timeout=None)
        self.user_id = user_id; self.char_id = char_id; self.char_name = char_name

    @discord.ui.button(label="Zaakceptuj", style=discord.ButtonStyle.success)
    async def accept(self, interaction: discord.Interaction, button: discord.ui.Button):
        conn = get_db_conn(); cur = conn.cursor()
        cur.execute("DELETE FROM characters WHERE id = %s", (self.char_id,))
        conn.commit(); cur.close(); conn.close()
        try:
            guild = interaction.guild
            member = guild.get_member(self.user_id) or await guild.fetch_member(self.user_id)
            if member: await update_character_roles(member)
        except: pass
        user = await interaction.client.fetch_user(self.user_id)
        try: await user.send(f"✅ Wniosek o usunięcie postaci **{self.char_name}** zaakceptowany.")
        except: pass
        await interaction.response.edit_message(content=f"✅ Usunięto postać **{self.char_name}**.", view=None)

    @discord.ui.button(label="Odrzuć", style=discord.ButtonStyle.danger)
    async def reject(self, interaction: discord.Interaction, button: discord.ui.Button):
        user = await interaction.client.fetch_user(self.user_id)
        try: await user.send(f"❌ Wniosek o usunięcie postaci **{self.char_name}** odrzucony.")
        except: pass
        await interaction.response.edit_message(content=f"❌ Odrzucono wniosek.", view=None)

# ==========================================================
#                   GŁÓWNA KLASA BOTA
# ==========================================================
class MyBot(commands.Bot):
    def __init__(self):
        super().__init__(command_prefix="!", intents=discord.Intents.all())
    async def setup_hook(self):
        init_db()
        self.add_view(VerificationInitView())
        self.add_view(UrzadView())
        self.add_view(RejestracjaView())

bot = MyBot()

@bot.command(name="sync")
@commands.has_permissions(administrator=True)
async def sync_cmd(ctx):
    # Usunięcie zduplikowanych tożsamości
    conn = get_db_conn()
    cur = conn.cursor()
    try:
        cur.execute("""
            DELETE FROM characters a
            USING characters b
            WHERE a.id > b.id
              AND a.user_id = b.user_id
              AND a.name = b.name;
        """)
        cur.execute("""
            DELETE FROM characters
            WHERE id IN (
                SELECT id FROM (
                    SELECT id, ROW_NUMBER() OVER (PARTITION BY user_id ORDER BY id ASC) as rn
                    FROM characters
                ) t WHERE t.rn > 2
            );
        """)
        conn.commit()
        db_cleanup_status = "✅ Baza danych została oczyszczona ze zduplikowanych dowodów!"
    except Exception as e:
        conn.rollback()
        db_cleanup_status = f"❌ Wystąpił błąd przy oczyszczaniu bazy: {e}"
    finally:
        cur.close()
        conn.close()

    await bot.http.bulk_upsert_global_commands(bot.user.id, [])
    bot.tree.copy_global_to(guild=ctx.guild)
    synced = await bot.tree.sync(guild=ctx.guild)
    await ctx.send(f"✅ Zsynchronizowano {len(synced)} komend. Duplikaty zostały usunięte.\n{db_cleanup_status}")

# ==========================================================
#                   KOMENDY UKOŚNIKOWE I TEKSTOWE
# ==========================================================
@bot.tree.command(name="weryfikacja", description="Wysyła panel weryfikacyjny")
@app_commands.check(is_allowed_guild)
async def weryfikacja(interaction: discord.Interaction):
    if not interaction.user.guild_permissions.administrator: return
    embed = discord.Embed(title="System Weryfikacji Zielona Góra RP", description="Kliknij poniżej by się zweryfikować", color=discord.Color.blue())
    embed.set_footer(text="Zielona Góra RP • Bezpieczeństwo")
    await interaction.channel.send(embed=embed, view=VerificationInitView())
    await interaction.response.send_message("✅ Wysłano panel weryfikacji.", ephemeral=True)

@bot.tree.command(name="urzad", description="Wysyła panel urzędu")
@app_commands.check(is_allowed_guild)
async def urzad(interaction: discord.Interaction):
    if not interaction.user.guild_permissions.administrator: return
    embed = discord.Embed(title="🪪 URZĄD - DOWODY OSOBISTE", description="Wybierz przycisk, aby wyrobić dowód lub sprawdzić swoje dane.", color=discord.Color.dark_embed())
    await interaction.channel.send(embed=embed, view=UrzadView())
    await interaction.response.send_message("✅ Panel urzędu został wysłany.", ephemeral=True)

@bot.tree.command(name="rejestracja", description="Wysyła panel rejestracji pojazdów")
@app_commands.check(is_allowed_guild)
async def rejestracja(interaction: discord.Interaction):
    # Usunięto ograniczenie do roli administratora, aby każdy gracz mógł wysłać panel
    target_chan = interaction.guild.get_channel(ID_KANAL_REJESTRACJA)
    if not target_chan:
        return await interaction.response.send_message("❌ Kanał rejestracji nie istnieje!", ephemeral=True)

    embed = discord.Embed(title="🚗 REJESTR POJAZDÓW", description="Wypełnij formularz, a następnie dodaj zdjęcie przez `/dodaj_zdjecie`.", color=discord.Color.green())
    await target_chan.send(embed=embed, view=RejestracjaView())
    await interaction.response.send_message("✅ Panel rejestracji pojazdów został wysłany na odpowiedni kanał.", ephemeral=True)

@bot.tree.command(name="dodaj_zdjecie", description="Dodaj zdjęcie załącznikiem do pojazdu")
@app_commands.describe(plik="Załącz plik zdjęcia pojazdu")
@app_commands.check(is_allowed_guild)
async def dodaj_zdjecie(interaction: discord.Interaction, plik: discord.Attachment):
    await interaction.response.defer(ephemeral=True)
    try:
        data = pending_vehicle_images.get(interaction.user.id)
        if not data:
            return await interaction.followup.send("❌ Nie masz wypełnionego formularza rejestracji auta!", ephemeral=True)

        conn = get_db_conn(); cur = conn.cursor()
        cur.execute("INSERT INTO vehicles (char_id, brand, plate, color, image_url) VALUES (%s, %s, %s, %s, %s)", 
                    (data["cid"], data["ma"], data["ta"], data["ko"], plik.url))
        conn.commit(); cur.close(); conn.close()

        log_chan = interaction.guild.get_channel(ID_KANAL_POJAZD_LOG)
        if log_chan:
            emb_log = discord.Embed(title="✅ POJAZD ZAREJESTROWANY", color=discord.Color.green(), timestamp=datetime.now())
            emb_log.add_field(name="Właściciel", value=data["owner"], inline=True)
            emb_log.add_field(name="Pojazd", value=data["ma"], inline=True)
            emb_log.add_field(name="Kolor", value=data["ko"], inline=True)
            emb_log.add_field(name="Tablice", value=f"`{data['ta']}`", inline=False)
            emb_log.set_image(url=plik.url)
            emb_log.set_footer(text="Wydział Komunikacji • Zielona Góra RP")
            await log_chan.send(embed=emb_log)

        del pending_vehicle_images[interaction.user.id]
        await interaction.followup.send("✅ Zdjęcie zostało dodane i pojazd pomyślnie zarejestrowany!", ephemeral=True)
    except Exception as e:
        await interaction.followup.send(f"❌ Wystąpił błąd podczas dodawania zdjęcia: {e}", ephemeral=True)

@bot.tree.command(name="dowod", description="Zarządzaj kartami tożsamości")
@app_commands.choices(opcja=[
    app_commands.Choice(name="Usuń Postać", value="usun"),
    app_commands.Choice(name="Sprawdź Postacie Obywatela", value="sprawdz_innego")
])
@app_commands.check(is_allowed_guild)
async def dowod(interaction: discord.Interaction, opcja: app_commands.Choice[str], obywatel: discord.Member = None):
    verified_role = interaction.guild.get_role(ID_ROLA_ZWERYFIKOWANY)
    if verified_role and verified_role not in interaction.user.roles:
        return await interaction.response.send_message("❌ Musisz przejść weryfikację!", ephemeral=True)

    conn = get_db_conn(); cur = conn.cursor()

    if opcja.value == "sprawdz_innego":
        if not obywatel:
            cur.close(); conn.close()
            return await interaction.response.send_message("❌ Wskaż obywatela! Użyj komendy: `!sprawdz-postacie @obywatel`", ephemeral=True)
        
        cur.execute("SELECT name, roblox, origin, age, dreams FROM characters WHERE user_id = %s", (obywatel.id,))
        rows = cur.fetchall(); cur.close(); conn.close()
        if not rows:
            return await interaction.response.send_message(f"❌ Obywatel {obywatel.display_name} nie posiada dowodu.", ephemeral=True)
        
        embed = discord.Embed(title=f"🪪 Karty Postaci: {obywatel.display_name}", color=discord.Color.blue())
        for r in rows:
            _, _, avatar_url = await get_roblox_user_info(r[1])
            if avatar_url and not embed.thumbnail:
                embed.set_thumbnail(url=avatar_url)
            embed.add_field(name=f"👤 {r[0]}", value=f"• **Roblox:** `{r[1]}`\n• **Pochodzenie:** {r[2]}\n• **Wiek:** {r[3]}\n• **Marzenia:** {r[4]}", inline=False)
        return await interaction.response.send_message(embed=embed, ephemeral=True)

    elif opcja.value == "usun":
        cur.execute("SELECT id, name FROM characters WHERE user_id = %s", (interaction.user.id,))
        rows = cur.fetchall(); cur.close(); conn.close()
        
        if not rows:
            return await interaction.response.send_message("❌ Nie masz postaci do usunięcia.", ephemeral=True)
        
        class DelSelect(discord.ui.Select):
            def __init__(self, options):
                super().__init__(placeholder="Wybierz postać do usunięcia...", options=options)

            async def callback(self, sel_int: discord.Interaction):
                cid, cname = self.values[0].split("|")

                class ReasonModal(discord.ui.Modal, title="Usuwanie Postaci"):
                    reason = discord.ui.TextInput(label="Podaj powód", style=discord.TextStyle.paragraph, required=True)
                    def __init__(self, char_id, char_name):
                        super().__init__()
                        self.char_id = char_id
                        self.char_name = char_name

                    async def on_submit(self, modal_del_int: discord.Interaction):
                        admin_chan = modal_del_int.guild.get_channel(ID_KANAL_ADMIN_USUN)
                        if admin_chan:
                            msg = f"⚠️ **Wniosek o usunięcie postaci**\n**Gracz:** {modal_del_int.user.mention}\n**Postać:** {self.char_name}\n**Powód:** {self.reason.value}"
                            await admin_chan.send(content=msg, view=AdminDeleteView(modal_del_int.user.id, self.char_id, self.char_name))
                            await modal_del_int.response.send_message("✅ Wysłano wniosek do administracji.", ephemeral=True)
                        else:
                            await modal_del_int.response.send_message("❌ Brak kanału administracyjnego.", ephemeral=True)

                await sel_int.response.send_modal(ReasonModal(int(cid), cname))

        options = [discord.SelectOption(label=r[1], value=f"{r[0]}|{r[1]}") for r in rows]
        view = discord.ui.View()
        view.add_item(DelSelect(options))
        await interaction.response.send_message("Wybierz tożsamość do usunięcia:", view=view, ephemeral=True)

@bot.command(name="sprawdz-postacie")
async def sprawdz_postacie_txt(ctx, member: discord.Member = None):
    if ALLOWED_GUILD_ID != 0 and ctx.guild.id != ALLOWED_GUILD_ID: return
    target = member or ctx.author
    conn = get_db_conn(); cur = conn.cursor()
    cur.execute("SELECT name, roblox, origin, age, dreams FROM characters WHERE user_id = %s", (target.id,))
    rows = cur.fetchall(); cur.close(); conn.close()
    if not rows:
        return await ctx.send(f"❌ Użytkownik {target.display_name} nie posiada zarejestrowanych postaci.")
    
    embed = discord.Embed(title=f"🪪 Karty Postaci: {target.display_name}", color=discord.Color.blue())
    for r in rows:
        _, _, avatar_url = await get_roblox_user_info(r[1])
        if avatar_url and not embed.thumbnail:
            embed.set_thumbnail(url=avatar_url)
        embed.add_field(name=f"👤 {r[0]}", value=f"• **Roblox:** `{r[1]}`\n• **Pochodzenie:** {r[2]}\n• **Wiek:** {r[3]}\n• **Marzenia:** {r[4]}", inline=False)
    await ctx.send(embed=embed)

@bot.tree.command(name="pojazd", description="Zarządzaj pojazdami")
@app_commands.choices(opcja=[
    app_commands.Choice(name="Zmień Dane", value="edit"),
    app_commands.Choice(name="Sprawdź Pojazdy Obywatela", value="list_innego")
])
@app_commands.check(is_allowed_guild)
async def pojazd(interaction: discord.Interaction, opcja: app_commands.Choice[str], obywatel: discord.Member = None):
    verified_role = interaction.guild.get_role(ID_ROLA_ZWERYFIKOWANY)
    if verified_role and verified_role not in interaction.user.roles:
        return await interaction.response.send_message("❌ Musisz przejść weryfikację!", ephemeral=True)

    conn = get_db_conn(); cur = conn.cursor()

    if opcja.value == "list_innego":
        if not obywatel:
            cur.close(); conn.close()
            return await interaction.response.send_message("❌ Wskaż obywatela! Użyj: `/pojazd list_innego @obywatel`", ephemeral=True)
        cur.execute("SELECT id, name FROM characters WHERE user_id = %s", (obywatel.id,))
        chars = cur.fetchall()
        embed = discord.Embed(title=f"🚘 Flota: {obywatel.display_name}", color=discord.Color.green())
        for cid, cname in chars:
            cur.execute("SELECT brand, plate, color, image_url FROM vehicles WHERE char_id = %s", (cid,))
            v_rows = cur.fetchall()
            v_txt = "\n".join([f"• 🚗 **{v[0]}** | Rej: `{v[1]}` | Kolor: {v[2]}" for v in v_rows]) if v_rows else "Brak aut."
            embed.add_field(name=f"Postać: {cname}", value=v_txt, inline=False)
        cur.close(); conn.close()
        return await interaction.response.send_message(embed=embed, ephemeral=True)

    elif opcja.value == "edit":
        cur.execute("SELECT v.id, v.brand, v.plate FROM vehicles v JOIN characters c ON v.char_id = c.id WHERE c.user_id = %s", (interaction.user.id,))
        vehs = cur.fetchall()
        if not vehs:
            cur.close(); conn.close()
            return await interaction.response.send_message("❌ Nie posiadasz pojazdów.", ephemeral=True)

        class EditModal(discord.ui.Modal, title="Edycja Pojazdu"):
            nr = discord.ui.TextInput(label="Nowa Rejestracja", required=False)
            nk = discord.ui.TextInput(label="Nowy Kolor", required=False)
            def __init__(self, vid):
                super().__init__()
                self.vid = vid

            async def on_submit(self, modal_e_int: discord.Interaction):
                c = get_db_conn(); cu = c.cursor()
                if self.nr.value:
                    cu.execute("UPDATE vehicles SET plate = %s WHERE id = %s", (self.nr.value.upper(), self.vid))
                if self.nk.value:
                    cu.execute("UPDATE vehicles SET color = %s WHERE id = %s", (self.nk.value, self.vid))
                c.commit(); cu.close(); cu.close()
                await modal_e_int.response.send_message("✅ Zaktualizowano.", ephemeral=True)

        class EditSel(discord.ui.Select):
            def __init__(self, options):
                super().__init__(placeholder="Wybierz auto...", options=options)
            async def callback(self, sel_e_int: discord.Interaction):
                await sel_e_int.response.send_modal(EditModal(int(self.values[0])))

        v = discord.ui.View()
        v.add_item(EditSel([discord.SelectOption(label=f"{r[1]} [{r[2]}]", value=str(r[0])) for r in vehs]))
        cur.close(); conn.close()
        await interaction.response.send_message("Wybierz auto do edycji:", view=v, ephemeral=True)

@bot.tree.command(name="mandat", description="Wystawia mandat")
@app_commands.check(is_allowed_guild)
async def mandat(interaction: discord.Interaction, wystawiajacy: discord.Member, otrzymujacy: discord.Member):
    if interaction.guild.get_role(ID_ROLA_MANDAT) not in interaction.user.roles:
        return await interaction.response.send_message("❌ Brak uprawnień.", ephemeral=True)

    class MModal(discord.ui.Modal, title="Mandat"):
        k = discord.ui.TextInput(label="Kwota (ZŁ)")
        p = discord.ui.TextInput(label="Powód", style=discord.TextStyle.paragraph)

        async def on_submit(self, modal_m_int: discord.Interaction):
            try: kwota_val = int(self.k.value)
            except: return await modal_m_int.response.send_message("❌ Błędna kwota.", ephemeral=True)
            
            e = discord.Embed(title="🚨 MANDAT", color=discord.Color.red(), timestamp=datetime.now())
            e.add_field(name="Funkcjonariusz", value=wystawiajacy.mention, inline=True)
            e.add_field(name="Obywatel", value=otrzymujacy.mention, inline=True)
            e.add_field(name="Kwota", value=f"{kwota_val:,} ZŁ".replace(",", " "), inline=False)
            e.add_field(name="Powód", value=f"```{self.p.value}```", inline=False)
            e.set_footer(text="Policja • Zielona Góra RP")
            await modal_m_int.guild.get_channel(ID_KANAL_MANDAT).send(content=otrzymujacy.mention, embed=e)
            await modal_m_int.response.send_message("✅ Wystawiono mandat.", ephemeral=True)

    await interaction.response.send_modal(MModal())

@bot.tree.command(name="wyrok", description="Wystawia wyrok")
@app_commands.check(is_allowed_guild)
async def wyrok(interaction: discord.Interaction, wystawiajacy: discord.Member, otrzymujacy: discord.Member):
    if interaction.guild.get_role(ID_ROLA_MANDAT) not in interaction.user.roles: 
        return await interaction.response.send_message("❌ Brak uprawnień.", ephemeral=True)

    class WyrokModal(discord.ui.Modal, title="Wyrok Sądowy"):
        k = discord.ui.TextInput(label="Kara Pieniężna (ZŁ)")
        m = discord.ui.TextInput(label="Miesiące")
        z = discord.ui.TextInput(label="Zarzuty", style=discord.TextStyle.paragraph)

        async def on_submit(self, modal_w_int: discord.Interaction):
            try: kwota_val = int(self.k.value)
            except: return await modal_w_int.response.send_message("❌ Błędna kwota.", ephemeral=True)
            try: miesiace_val = int(self.m.value)
            except: return await modal_w_int.response.send_message("❌ Błędne miesiące.", ephemeral=True)

            e = discord.Embed(title="🚨 WYROK SĄDOWY", color=discord.Color.red(), timestamp=datetime.now())
            e.add_field(name="Sędzia", value=wystawiajacy.mention, inline=True)
            e.add_field(name="Skazany", value=otrzymujacy.mention, inline=True)
            e.add_field(name="Grzywna", value=f"{kwota_val:,} ZŁ".replace(",", " "), inline=True)
            e.add_field(name="Odsiadka", value=f"{miesiace_val} miesięcy", inline=True)
            e.add_field(name="Zarzuty", value=f"```\n{self.z.value}\n```", inline=False)
            e.set_footer(text="Sąd • Zielona Góra RP")

            channel = modal_w_int.guild.get_channel(ID_KANAL_WYROK)
            if channel:
                await channel.send(content=otrzymujacy.mention, embed=e)
                await modal_w_int.response.send_message("✅ Wyrok wystawiony.", ephemeral=True)
            else:
                await modal_w_int.response.send_message("❌ Brak kanału wyroków.", ephemeral=True)

    await interaction.response.send_modal(WyrokModal())

@bot.tree.command(name="ban", description="Rejestruje blokadę")
@app_commands.check(is_allowed_guild)
async def ban(interaction: discord.Interaction):
    if interaction.guild.get_role(ID_ROLA_BAN) not in interaction.user.roles:
        return await interaction.response.send_message("❌ Brak uprawnień.", ephemeral=True)

    class BModal(discord.ui.Modal, title="Blokada Roblox"):
        n = discord.ui.TextInput(label="Nick Roblox")
        z = discord.ui.TextInput(label="Powód")
        t = discord.ui.TextInput(label="Czas")
        d = discord.ui.TextInput(label="Dowody", required=False)

        async def on_submit(self, modal_b_int: discord.Interaction):
            e = discord.Embed(title="🔨 Blokada Serwerowa", color=discord.Color.dark_red(), timestamp=datetime.now())
            e.add_field(name="👤 Roblox", value=self.n.value, inline=True)
            e.add_field(name="👮 Wystawił", value=modal_b_int.user.mention, inline=True)
            e.add_field(name="⏳ Czas", value=self.t.value, inline=True)
            e.add_field(name="📝 Powód", value=self.z.value, inline=False)
            if self.d.value: e.add_field(name="🔗 Dowody", value=self.d.value, inline=False)
            e.set_footer(text="Administracja • Zielona Góra RP")
            await modal_b_int.guild.get_channel(ID_KANAL_BAN).send(embed=e)
            await modal_b_int.response.send_message("✅ Zarejestrowano blokadę.", ephemeral=True)

    await interaction.response.send_modal(BModal())

@bot.tree.command(name="rp", description="Zarządzaj sesją Roleplay")
@app_commands.choices(akcja=[app_commands.Choice(name="Start RP", value="start"), app_commands.Choice(name="End RP", value="end")])
async def rp(interaction: discord.Interaction, akcja: app_commands.Choice[str]):
    if interaction.guild.get_role(ID_ROLA_RP) not in interaction.user.roles: return await interaction.response.send_message("❌ Brak uprawnień.", ephemeral=True)
    conn = get_db_conn(); cur = conn.cursor()
    cur.execute("UPDATE rp_state SET active = %s WHERE id = 1", (akcja.value == "start",))
    conn.commit(); cur.close(); conn.close()
    embed = discord.Embed(title=f"{'🎭 START' if akcja.value=='start' else '🛑 KONIEC'} ROLEPLAY", color=discord.Color.green() if akcja.value=="start" else discord.Color.red())
    embed.set_image(url=GIF_START_RP if akcja.value=="start" else GIF_END_RP)
    await interaction.guild.get_channel(ID_KANAL_RP).send(content="@everyone" if akcja.value=="start" else "", embed=embed)
    await interaction.response.send_message(f"✅ RP {akcja.value}.", ephemeral=True)

@bot.tree.command(name="try", description="Wykonaj akcję losową /try")
async def try_cmd(interaction: discord.Interaction, wiadomosc: str):
    if interaction.channel_id != ID_KANAL_TRY: return await interaction.response.send_message("❌ Zły kanał.", ephemeral=True)
    res = random.choice(["UDANE", "NIEUDANE"])
    color = discord.Color.green() if res == "UDANE" else discord.Color.red()
    embed = discord.Embed(title=f"🎲 Próba: {res}", description=f"{interaction.user.mention} {wiadomosc}", color=color)
    await interaction.response.send_message(content=interaction.user.mention, embed=embed)

@bot.tree.command(name="warn", description="Nadaj warn użytkownikowi")
async def warn(interaction: discord.Interaction, osoba: discord.Member):
    if interaction.guild.get_role(ID_ROLA_WARN) not in interaction.user.roles: return await interaction.response.send_message("❌ Brak uprawnień.", ephemeral=True)
    conn = get_db_conn(); cur = conn.cursor()
    cur.execute("INSERT INTO user_warns (user_id, count) VALUES (%s, 1) ON CONFLICT (user_id) DO UPDATE SET count = user_warns.count + 1 RETURNING count", (osoba.id,))
    c = cur.fetchone()[0]; conn.commit(); cur.close(); conn.close()
    if c >= 4: await interaction.guild.get_channel(ID_KANAL_BAN_LISTA).send(f"🚨 {osoba.mention} ma 4 warny!")
    log_emb = discord.Embed(title="⚠️ NADANO OSTRZEŻENIE", description=f"Ukarany: {osoba.mention}\nStatus: {c}/4", color=discord.Color.orange())
    await interaction.guild.get_channel(ID_KANAL_WARN_LOG).send(embed=log_emb)
    await interaction.response.send_message(f"✅ Nadano warna ({c}/4).", ephemeral=True)

@bot.tree.command(name="plus-minus", description="Dodaj plusa lub minusa członkowi administracji")
@app_commands.describe(osoba="Użytkownik administracji", akcja="Plus lub Minus")
@app_commands.choices(akcja=[
    app_commands.Choice(name="Plus", value="plus"),
    app_commands.Choice(name="Minus", value="minus")
])
@app_commands.check(is_allowed_guild)
async def plus_minus(interaction: discord.Interaction, osoba: discord.Member, akcja: app_commands.Choice[str]):
    if not interaction.user.guild_permissions.administrator:
        return await interaction.response.send_message("❌ Brak uprawnień do użycia tej komendy!", ephemeral=True)
        
    base_admin_role = interaction.guild.get_role(ID_ROLA_ADMINISTRATOR_BAZA)
    if not base_admin_role or base_admin_role not in osoba.roles:
        return await interaction.response.send_message("❌ Możesz zarządzać plusami/minusami tylko dla członków administracji!", ephemeral=True)
        
    await interaction.response.defer(ephemeral=False)
    
    current_val = get_plus_minus_value(osoba)
    
    if akcja.value == "plus":
        new_val = current_val + 1
        if new_val == 3:
            success, msg = await promote_member(interaction, osoba)
            await set_plus_minus_value(osoba, 0)
            if success:
                await interaction.followup.send(f"✅ {osoba.mention} otrzymał trzeciego plusa i awansował!\n{msg}")
            else:
                await set_plus_minus_value(osoba, 2)
                await interaction.followup.send(f"❌ Awans nie powiódł się: {msg}. Pozostawiono 2 plusy.")
        else:
            await set_plus_minus_value(osoba, new_val)
            await interaction.followup.send(f"✅ Dodano plusa dla {osoba.mention}. Nowy stan plusów/minusów: {new_val}")
            
    elif akcja.value == "minus":
        new_val = current_val - 1
        if new_val == -3:
            success, msg = await demote_member(interaction, osoba, triggered_by_minus=True)
            await set_plus_minus_value(osoba, 0)
            if success:
                await interaction.followup.send(f"✅ {osoba.mention} otrzymał trzeciego minusa i został zdegradowany/usunięty!\n{msg}")
            else:
                await interaction.followup.send(f"❌ Degradacja nie powiodła się: {msg}.")
        else:
            await set_plus_minus_value(osoba, new_val)
            await interaction.followup.send(f"✅ Dodano minusa dla {osoba.mention}. Nowy stan plusów/minusów: {new_val}")

@bot.tree.command(name="awans-degrad", description="Awansuj lub zdegraduj członka administracji")
@app_commands.describe(osoba="Użytkownik administracji", akcja="Awans lub Degradacja")
@app_commands.choices(akcja=[
    app_commands.Choice(name="Awans", value="awans"),
    app_commands.Choice(name="Degradacja", value="degrad")
])
@app_commands.check(is_allowed_guild)
async def awans_degrad(interaction: discord.Interaction, osoba: discord.Member, akcja: app_commands.Choice[str]):
    if not interaction.user.guild_permissions.administrator:
        return await interaction.response.send_message("❌ Brak uprawnień do użycia tej komendy!", ephemeral=True)
        
    base_admin_role = interaction.guild.get_role(ID_ROLA_ADMINISTRATOR_BAZA)
    if not base_admin_role or base_admin_role not in osoba.roles:
        return await interaction.response.send_message("❌ Ten użytkownik nie należy do administracji!", ephemeral=True)
        
    await interaction.response.defer(ephemeral=False)
    
    if akcja.value == "awans":
        success, msg = await promote_member(interaction, osoba)
        if success:
            await set_plus_minus_value(osoba, 0)
            await interaction.followup.send(f"✅ Pomyślnie awansowano!\n{msg}")
        else:
            await interaction.followup.send(f"❌ Błąd: {msg}")
            
    elif akcja.value == "degrad":
        success, msg = await demote_member(interaction, osoba)
        if success:
            await set_plus_minus_value(osoba, 0)
            await interaction.followup.send(f"✅ Pomyślnie zdegradowano!\n{msg}")
        else:
            await interaction.followup.send(f"❌ Błąd: {msg}")

@bot.tree.command(name="oglos", description="Wysyła ogłoszenie z pingiem @everyone")
@app_commands.describe(wiadomosc="Treść ogłoszenia do wysłania")
@app_commands.check(is_allowed_guild)
async def oglos(interaction: discord.Interaction, wiadomosc: str):
    if not interaction.user.guild_permissions.administrator:
        return await interaction.response.send_message("❌ Brak uprawnień do użycia tej komendy!", ephemeral=True)
    
    embed = discord.Embed(
        title="📢 OGŁOSZENIE",
        description=wiadomosc,
        color=discord.Color.blue(),
        timestamp=datetime.now()
    )
    embed.set_footer(text="Zielona Góra RP")
    
    await interaction.channel.send(content="@everyone", embed=embed)
    await interaction.response.send_message("✅ Ogłoszenie wysłane pomyślnie!", ephemeral=True)

@bot.tree.command(name="lista-administracji", description="Wysyła aktualną listę administracji")
@app_commands.check(is_allowed_guild)
async def lista_administracji(interaction: discord.Interaction):
    if not interaction.user.guild_permissions.administrator:
        return await interaction.response.send_message("❌ Brak uprawnień!", ephemeral=True)

    await interaction.response.defer(ephemeral=True)
    target_channel = interaction.guild.get_channel(1584259094456438945)
    if not target_channel:
        return await interaction.followup.send("❌ Kanał do listy administracji nie istnieje!", ephemeral=True)

    # Definicja ról administracji z podziałem na kategorie i stopnie
    categories = {
        "==( 🛡️・Zarząd ADM・ 🛡️ )==": [
            (1579187063989731438, "Project Leader"),
            (1579187063989731440, "Founder"),
            (1579187063989731439, "Owner"),
            (1583249839851053087, "Koalicja Obywatelska [TECHNIK]"),
            (1579187063939407890, "Management"),
            (1579187063939407888, "Trial Management"),
            (1579187063939407887, "Opiekun Administracji"),
            (1579187063939407882, "Community Manager")
        ],
        "==( 🛡️・Administratorzy・ 🛡️ )==": [
            (1579187063918694436, "Head Administrator"),
            (1579187063918694434, "Administrator"),
            (1579187063918694433, "Trial Administrator")
        ],
        "==( 🛡️・Moderacja・ 🛡️ )==": [
            (1579187063918694430, "Head Moderator"),
            (1579187063889330236, "Moderator"),
            (1579187063889330235, "Trial Moderator")
        ],
        "==( 🛡️・Support・ 🛡️ )==": [
            (1579187063889330232, "Head Support"),
            (1579187063889330231, "Support"),
            (1579187063889330230, "Trial Support")
        ]
    }

    embed = discord.Embed(
        title="🛡️ EKIPA ADMINISTRACYJNA - ZIELONA GÓRA RP",
        description="Spis aktualnych osób piastujących stanowiska administracyjne na naszym projekcie.",
        color=discord.Color.blue(),
        timestamp=datetime.now()
    )
    embed.set_footer(text="Zielona Góra RP • Spis Administracji")

    for cat_name, roles in categories.items():
        cat_content = ""
        for role_id, role_title in roles:
            role = interaction.guild.get_role(role_id)
            if role:
                members_with_role = role.members
                if members_with_role:
                    mentions = " ".join([m.mention for m in members_with_role])
                    cat_content += f"**{role_title}**:\n{mentions}\n"
        
        if not cat_content:
            cat_content = "*Brak obsady*"
        embed.add_field(name=cat_name, value=cat_content, inline=False)

    await target_channel.send(embed=embed)
    await interaction.followup.send(f"✅ Pomyślnie wysłano listę administracji na kanał {target_channel.mention}!", ephemeral=True)

@bot.event
async def on_ready():
    print(f"✅ Bot {bot.user} online i gotowy do pracy.")

bot_token = os.getenv("DISCORD") or os.getenv("DISCORD_TOKEN") or os.getenv("TOKEN")
if not bot_token:
    raise ValueError("Brak tokenu bota w zmiennych środowiskowych Railway!")

bot.run(bot_token)
