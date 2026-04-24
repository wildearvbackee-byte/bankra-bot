import discord
from discord.ext import commands, tasks
from discord import app_commands
import aiosqlite
import random
import time
import asyncio

import os
TOKEN = os.getenv("TOKEN")
DB = "bankra.db"

intents = discord.Intents.default()
bot = commands.Bot(command_prefix="!", intents=intents)

# ---------------- DATABASE ----------------
async def init_db():
    async with aiosqlite.connect(DB) as db:
        await db.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            wallet INTEGER DEFAULT 0,
            bank INTEGER DEFAULT 0,
            last_daily INTEGER DEFAULT 0,
            last_work INTEGER DEFAULT 0
        )
        """)

        await db.execute("""
        CREATE TABLE IF NOT EXISTS inventory (
            user_id INTEGER,
            item TEXT,
            amount INTEGER
        )
        """)

        await db.execute("""
        CREATE TABLE IF NOT EXISTS shops (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            owner_id INTEGER,
            item TEXT,
            price INTEGER
        )
        """)

        await db.commit()

# ---------------- USER ----------------
async def get_user(uid):
    async with aiosqlite.connect(DB) as db:
        cur = await db.execute("SELECT * FROM users WHERE user_id=?", (uid,))
        user = await cur.fetchone()
        if not user:
            await db.execute("INSERT INTO users (user_id) VALUES (?)", (uid,))
            await db.commit()
            return (uid, 0, 0, 0, 0)
        return user

async def update_user(uid, wallet=None, bank=None, last_daily=None, last_work=None):
    async with aiosqlite.connect(DB) as db:
        if wallet is not None:
            await db.execute("UPDATE users SET wallet=? WHERE user_id=?", (wallet, uid))
        if bank is not None:
            await db.execute("UPDATE users SET bank=? WHERE user_id=?", (bank, uid))
        if last_daily is not None:
            await db.execute("UPDATE users SET last_daily=? WHERE user_id=?", (last_daily, uid))
        if last_work is not None:
            await db.execute("UPDATE users SET last_work=? WHERE user_id=?", (last_work, uid))
        await db.commit()

# ---------------- INVENTORY ----------------
async def add_item(uid, item, amount=1):
    async with aiosqlite.connect(DB) as db:
        cur = await db.execute("SELECT amount FROM inventory WHERE user_id=? AND item=?", (uid, item))
        data = await cur.fetchone()

        if data:
            await db.execute("UPDATE inventory SET amount=? WHERE user_id=? AND item=?", (data[0]+amount, uid, item))
        else:
            await db.execute("INSERT INTO inventory VALUES (?,?,?)", (uid, item, amount))

        await db.commit()

async def remove_item(uid, item, amount=1):
    async with aiosqlite.connect(DB) as db:
        cur = await db.execute("SELECT amount FROM inventory WHERE user_id=? AND item=?", (uid, item))
        data = await cur.fetchone()

        if not data or data[0] < amount:
            return False

        new = data[0] - amount

        if new <= 0:
            await db.execute("DELETE FROM inventory WHERE user_id=? AND item=?", (uid, item))
        else:
            await db.execute("UPDATE inventory SET amount=? WHERE user_id=? AND item=?", (new, uid, item))

        await db.commit()
        return True

# ---------------- READY ----------------
@bot.event
async def on_ready():
    await init_db()
    await bot.tree.sync()
    interest_loop.start()
    print("🏦 Bankra GOD-TIER ONLINE")

# ---------------- INTEREST ----------------
@tasks.loop(minutes=10)
async def interest_loop():
    async with aiosqlite.connect(DB) as db:
        await db.execute("UPDATE users SET bank = bank + (bank * 0.01)")
        await db.commit()

# ---------------- BALANCE ----------------
@bot.tree.command(name="balance", description="Check your Bankra balance")
async def balance(i: discord.Interaction):
    u = await get_user(i.user.id)

    embed = discord.Embed(title="🏦 Bankra Account", color=0xf1c40f)
    embed.add_field(name="Wallet", value=f"{u[1]} 💰")
    embed.add_field(name="Bank", value=f"{u[2]} 🏦")

    await i.response.send_message(embed=embed)

# ---------------- DAILY ----------------
@bot.tree.command(name="daily", description="Claim daily reward")
async def daily(i: discord.Interaction):
    u = await get_user(i.user.id)
    now = int(time.time())

    if now - u[3] < 86400:
        return await i.response.send_message("⏳ Already claimed")

    reward = random.randint(500, 1200)
    await update_user(i.user.id, wallet=u[1]+reward, last_daily=now)

    await i.response.send_message(f"💰 +{reward}")

# ---------------- WORK ----------------
@bot.tree.command(name="work", description="Work for money")
async def work(i: discord.Interaction):
    u = await get_user(i.user.id)
    now = int(time.time())

    if now - u[4] < 3600:
        return await i.response.send_message("⏳ Cooldown")

    reward = random.randint(100, 500)
    await update_user(i.user.id, wallet=u[1]+reward, last_work=now)

    await i.response.send_message(f"🛠️ +{reward}")

# ---------------- INVENTORY ----------------
@bot.tree.command(name="inventory", description="View your items")
async def inventory(i: discord.Interaction):
    async with aiosqlite.connect(DB) as db:
        cur = await db.execute("SELECT item,amount FROM inventory WHERE user_id=?", (i.user.id,))
        items = await cur.fetchall()

    if not items:
        return await i.response.send_message("📭 Empty inventory")

    e = discord.Embed(title="🎒 Inventory", color=0xf1c40f)
    for it in items:
        e.add_field(name=it[0], value=f"x{it[1]}", inline=True)

    await i.response.send_message(embed=e)

# ---------------- SHOP ----------------
@bot.tree.command(name="shop_add", description="List item on market")
async def shop_add(i: discord.Interaction, item:str, price:int):
    async with aiosqlite.connect(DB) as db:
        await db.execute("INSERT INTO shops (owner_id,item,price) VALUES (?,?,?)", (i.user.id,item,price))
        await db.commit()

    await i.response.send_message(f"🛒 Listed {item}")

@bot.tree.command(name="shop_list", description="View market")
async def shop_list(i: discord.Interaction):
    async with aiosqlite.connect(DB) as db:
        cur = await db.execute("SELECT id,item,price FROM shops")
        data = await cur.fetchall()

    if not data:
        return await i.response.send_message("Empty market")

    e = discord.Embed(title="🏪 Market", color=0xf1c40f)
    for d in data[:10]:
        e.add_field(name=f"ID {d[0]}", value=f"{d[1]} - {d[2]}", inline=False)

    await i.response.send_message(embed=e)

@bot.tree.command(name="shop_buy", description="Buy item from market")
async def shop_buy(i: discord.Interaction, item_id:int):
    async with aiosqlite.connect(DB) as db:
        cur = await db.execute("SELECT item,price FROM shops WHERE id=?", (item_id,))
        it = await cur.fetchone()

        if not it:
            return await i.response.send_message("Not found")

        u = await get_user(i.user.id)

        if u[1] < it[1]:
            return await i.response.send_message("❌ Not enough money")

        await db.execute("DELETE FROM shops WHERE id=?", (item_id,))
        await db.commit()

    await update_user(i.user.id, wallet=u[1]-it[1])
    await add_item(i.user.id, it[0])

    await i.response.send_message(f"✅ Bought {it[0]}")

# ---------------- TRADE ----------------
@bot.tree.command(name="trade_give", description="Give items to players")
async def trade(i: discord.Interaction, user:discord.Member, item:str, amount:int):
    ok = await remove_item(i.user.id, item, amount)

    if not ok:
        return await i.response.send_message("❌ Not enough items")

    await add_item(user.id, item, amount)

    await i.response.send_message(f"🔁 Sent {amount} {item}")

# ---------------- DUEL ----------------
@bot.tree.command(name="duel", description="PvP coin duel")
async def duel(i: discord.Interaction, user:discord.Member, bet:int):
    u1 = await get_user(i.user.id)
    u2 = await get_user(user.id)

    if u1[1] < bet or u2[1] < bet:
        return await i.response.send_message("❌ Not enough funds")

    winner = random.choice([i.user, user])
    loser = user if winner == i.user else i.user

    await update_user(winner.id, wallet=(await get_user(winner.id))[1] + bet)
    await update_user(loser.id, wallet=(await get_user(loser.id))[1] - bet)

    await i.response.send_message(f"⚔️ {winner.mention} wins {bet} coins!")

# ---------------- ROCKET ----------------
class Rocket(discord.ui.View):
    def __init__(self, user, bet):
        super().__init__(timeout=15)
        self.user = user
        self.bet = bet
        self.mult = 1.0
        self.crash = random.uniform(1.5,5.0)
        self.cashed = False

    @discord.ui.button(label="💰 Cash Out", style=discord.ButtonStyle.green)
    async def cash(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user != self.user:
            return
        self.cashed = True
        self.stop()

@bot.tree.command(name="rocket", description="Crash gambling game")
async def rocket(i: discord.Interaction, bet:int):
    u = await get_user(i.user.id)

    if bet > u[1]:
        return await i.response.send_message("❌ Not enough")

    view = Rocket(i.user, bet)
    await i.response.send_message("🚀 Launching...", view=view)

    while not view.cashed and view.mult < view.crash:
        await asyncio.sleep(1)
        view.mult += random.uniform(0.2,0.7)
        await i.edit_original_response(content=f"🚀 {round(view.mult,2)}x", view=view)

    if view.cashed:
        win = int(bet * view.mult)
        await update_user(i.user.id, wallet=u[1]+win)
        await i.edit_original_response(content=f"💰 Cashout {round(view.mult,2)}x → {win}")
    else:
        await update_user(i.user.id, wallet=u[1]-bet)
        await i.edit_original_response(content=f"💥 Crashed at {round(view.crash,2)}x")

# ---------------- LEADERBOARD ----------------
@bot.tree.command(name="leaderboard", description="Richest players")
async def lb(i: discord.Interaction):
    async with aiosqlite.connect(DB) as db:
        cur = await db.execute("SELECT user_id, wallet+bank FROM users ORDER BY wallet+bank DESC LIMIT 10")
        data = await cur.fetchall()

    text = ""
    for idx, row in enumerate(data,1):
        user = await bot.fetch_user(row[0])
        text += f"{idx}. {user.name} - {row[1]}\n"

    e = discord.Embed(title="🏆 Bankra Leaderboard", description=text, color=0xf1c40f)
    await i.response.send_message(embed=e)

bot.run(TOKEN)