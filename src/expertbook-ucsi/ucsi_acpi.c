// SPDX-License-Identifier: GPL-2.0
/*
 * UCSI ACPI driver
 *
 * Copyright (C) 2017, Intel Corporation
 * Author: Heikki Krogerus <heikki.krogerus@linux.intel.com>
 */

#include <linux/platform_device.h>
#include <linux/module.h>
#include <linux/acpi.h>
#include <linux/dmi.h>

#include "ucsi.h"

#define UCSI_DSM_UUID		"6f8398c2-7ca4-11e4-ad36-631042b5008f"
#define UCSI_DSM_FUNC_WRITE	1
#define UCSI_DSM_FUNC_READ	2

/* ASUS ExpertBook B3405CCA, see ucsi_expertbook_check_event() */
#define UCSI_EXPERTBOOK_PORTS	4

struct ucsi_expertbook {
	bool active;
	bool removing;			/* the connectors are about to be freed */
	struct mutex lock;		/* mailbox writes and everything below */
	struct delayed_work silence;	/* no answer at all */
	bool waiting;			/* ua->cmd is not answered yet */
	bool replay;			/* send ua->cmd again after the next ACK */
	bool ack_change;		/* the next ACK covers a change, too */
	bool busy;			/* the EC reported that it works on ua->cmd */
	u32 early;			/* the first part of an answer */
	u32 answer;			/* the answer to ua->cmd, 0 while waiting */
	unsigned int retries;		/* for ua->cmd */
	unsigned long missed;		/* acknowledged changes, status not read yet */
	u8 status[UCSI_EXPERTBOOK_PORTS + 1][14];	/* without the change bits */
};

struct ucsi_acpi {
	struct device *dev;
	struct ucsi *ucsi;
	void *base;
	bool check_bogus_event;
	guid_t guid;
	u64 cmd;
	struct ucsi_expertbook eb;
};

static unsigned int rescued;
module_param(rescued, uint, 0444);
MODULE_PARM_DESC(rescued, "Commands sent again because the EC gave no answer to them");

static int ucsi_acpi_dsm(struct ucsi_acpi *ua, int func)
{
	union acpi_object *obj;

	obj = acpi_evaluate_dsm(ACPI_HANDLE(ua->dev), &ua->guid, 1, func,
				NULL);
	if (!obj) {
		dev_err(ua->dev, "%s: failed to evaluate _DSM %d\n",
			__func__, func);
		return -EIO;
	}

	ACPI_FREE(obj);
	return 0;
}

static int ucsi_acpi_read_version(struct ucsi *ucsi, u16 *version)
{
	struct ucsi_acpi *ua = ucsi_get_drvdata(ucsi);
	int ret;

	ret = ucsi_acpi_dsm(ua, UCSI_DSM_FUNC_READ);
	if (ret)
		return ret;

	memcpy(version, ua->base + UCSI_VERSION, sizeof(*version));

	return 0;
}

static int ucsi_acpi_read_cci(struct ucsi *ucsi, u32 *cci)
{
	struct ucsi_acpi *ua = ucsi_get_drvdata(ucsi);

	memcpy(cci, ua->base + UCSI_CCI, sizeof(*cci));

	return 0;
}

static int ucsi_acpi_poll_cci(struct ucsi *ucsi, u32 *cci)
{
	struct ucsi_acpi *ua = ucsi_get_drvdata(ucsi);
	int ret;

	ret = ucsi_acpi_dsm(ua, UCSI_DSM_FUNC_READ);
	if (ret)
		return ret;

	return ucsi_acpi_read_cci(ucsi, cci);
}

static int ucsi_acpi_read_message_in(struct ucsi *ucsi, void *val, size_t val_len)
{
	struct ucsi_acpi *ua = ucsi_get_drvdata(ucsi);

	memcpy(val, ua->base + UCSI_MESSAGE_IN, val_len);

	return 0;
}

static int ucsi_acpi_write_message_out(struct ucsi *ucsi, void *data, size_t data_len)
{
	struct ucsi_acpi *ua = ucsi_get_drvdata(ucsi);

	if (!data || !data_len)
		return -EINVAL;

	if (ucsi->version <= UCSI_VERSION_1_2)
		memcpy(ua->base + UCSI_MESSAGE_OUT, data, data_len);
	else
		memcpy(ua->base + UCSIv2_MESSAGE_OUT, data, data_len);

	return 0;
}

static int ucsi_acpi_async_control(struct ucsi *ucsi, u64 command)
{
	struct ucsi_acpi *ua = ucsi_get_drvdata(ucsi);

	memcpy(ua->base + UCSI_CONTROL, &command, sizeof(command));
	ua->cmd = command;

	return ucsi_acpi_dsm(ua, UCSI_DSM_FUNC_WRITE);
}

static const struct ucsi_operations ucsi_acpi_ops = {
	.read_version = ucsi_acpi_read_version,
	.read_cci = ucsi_acpi_read_cci,
	.poll_cci = ucsi_acpi_poll_cci,
	.read_message_in = ucsi_acpi_read_message_in,
	.write_message_out = ucsi_acpi_write_message_out,
	.sync_control = ucsi_sync_control_common,
	.async_control = ucsi_acpi_async_control
};

static int ucsi_acer_read_version(struct ucsi *ucsi, u16 *version)
{
	struct ucsi_acpi *ua = ucsi_get_drvdata(ucsi);
	int ret;

	ret = ucsi_acpi_read_version(ucsi, version);
	if (ret)
		return ret;

	if (!*version) {
		dev_warn(ua->dev, "UCSI version is zero, assuming 1.2\n");
		*version = UCSI_VERSION_1_2;
	}

	return 0;
}

static const struct ucsi_operations ucsi_acer_ops = {
	.read_version = ucsi_acer_read_version,
	.read_cci = ucsi_acpi_read_cci,
	.poll_cci = ucsi_acpi_poll_cci,
	.read_message_in = ucsi_acpi_read_message_in,
	.write_message_out = ucsi_acpi_write_message_out,
	.sync_control = ucsi_sync_control_common,
	.async_control = ucsi_acpi_async_control
};

static int ucsi_hp_read_version(struct ucsi *ucsi, u16 *version)
{
	struct ucsi_acpi *ua = ucsi_get_drvdata(ucsi);
	int ret;

	ret = ucsi_acpi_read_version(ucsi, version);
	if (ret)
		return ret;

	/* Firmware fills in VERSION (1.0) only after the first command completes */
	if (!*version) {
		dev_warn(ua->dev, "UCSI version is zero, assuming 1.0\n");
		*version = UCSI_VERSION_1_0;
	}

	return 0;
}

static const struct ucsi_operations ucsi_hp_ops = {
	.read_version = ucsi_hp_read_version,
	.read_cci = ucsi_acpi_read_cci,
	.poll_cci = ucsi_acpi_poll_cci,
	.read_message_in = ucsi_acpi_read_message_in,
	.write_message_out = ucsi_acpi_write_message_out,
	.sync_control = ucsi_sync_control_common,
	.async_control = ucsi_acpi_async_control
};

static int ucsi_gram_sync_control(struct ucsi *ucsi, u64 command, u32 *cci,
				  void *val, size_t len, void *msg_out,
				  size_t msg_out_size)
{
	u16 bogus_change = UCSI_CONSTAT_POWER_LEVEL_CHANGE |
			   UCSI_CONSTAT_PDOS_CHANGE;
	struct ucsi_acpi *ua = ucsi_get_drvdata(ucsi);
	int ret;

	ret = ucsi_sync_control_common(ucsi, command, cci, val, len,
				       msg_out, msg_out_size);
	if (ret < 0)
		return ret;

	if (UCSI_COMMAND(ua->cmd) == UCSI_GET_PDOS &&
	    ua->cmd & UCSI_GET_PDOS_PARTNER_PDO(1) &&
	    ua->cmd & UCSI_GET_PDOS_SRC_PDOS)
		ua->check_bogus_event = true;

	if (UCSI_COMMAND(ua->cmd) == UCSI_GET_CONNECTOR_STATUS &&
	    ua->check_bogus_event) {
		/* Clear the bogus change */
		if (*(u16 *)val == bogus_change)
			*(u16 *)val = 0;

		ua->check_bogus_event = false;
	}

	return ret;
}

static const struct ucsi_operations ucsi_gram_ops = {
	.read_version = ucsi_acpi_read_version,
	.read_cci = ucsi_acpi_read_cci,
	.poll_cci = ucsi_acpi_poll_cci,
	.read_message_in = ucsi_acpi_read_message_in,
	.sync_control = ucsi_gram_sync_control,
	.async_control = ucsi_acpi_async_control
};

static int ucsi_dell_sync_control(struct ucsi *ucsi, u64 command, u32 *cci,
				  void *val, size_t len, void *msg_out,
				  size_t msg_out_size)
{
	int ret;

	ret = ucsi_sync_control_common(ucsi, command, cci, val, len,
				       msg_out, msg_out_size);
	if (ret < 0)
		return ret;

	if (UCSI_COMMAND(command) == UCSI_GET_CAPABILITY && val) {
		struct ucsi_capability *cap = val;

		if (cap->features & UCSI_CAP_ALT_MODE_DETAILS) {
			dev_warn(ucsi->dev,
				 "Firmware bug: broken altmode details reporting, disabling\n");
			cap->features &= ~UCSI_CAP_ALT_MODE_DETAILS;
		}
	}

	return ret;
}

static const struct ucsi_operations ucsi_dell_ops = {
	.read_version = ucsi_acpi_read_version,
	.read_cci = ucsi_acpi_read_cci,
	.poll_cci = ucsi_acpi_poll_cci,
	.read_message_in = ucsi_acpi_read_message_in,
	.sync_control = ucsi_dell_sync_control,
	.async_control = ucsi_acpi_async_control
};

/*
 * ASUS ExpertBook B3405CCA, BIOS 310 and 311, EC firmware 3.25 and 3.26.
 *
 * The EC notifies twice for a command: "busy", then the answer. For each one the
 * BIOS (_Q79) copies first the data, then the CCI out of a mailbox that the EC
 * may be writing at that moment, and clears the CCI there. So
 *
 * - the first notification can already have "command complete", but no data yet
 *   or not all of the CCI. The second one then has only the connector change.
 *   -> Wait for the second one. Send a command that returns data again, take the
 *   answer to any other command from both (eb->early).
 * - the answer to a reset can be cleared before the core, which polls for it,
 *   sees it. -> Keep it for the core (eb->answer). If there was no answer at all,
 *   send the reset again after 0.3, 0.9, 2.1, 4.5 and 9.3 seconds. The core does
 *   that only if the CCI holds something else, and gives up after 10 seconds.
 * - the answer to any other command can get lost.
 *   -> Acknowledge the connector change that is left, send the command again.
 *
 * The EC also reports a connector change after every GET_CONNECTOR_STATUS, with
 * change bits in the status that are always set:
 *
 * - The core does not acknowledge a change during init, and with one open the EC
 *   drops commands. -> Acknowledge a change with the answer that reports it.
 * - The core reads the status again one second after a connect change. That
 *   raises the next change, and so on without end. -> Hide a change that comes
 *   from reading the status if the status is the same as before.
 *
 * Changes that the core may not have seen are kept in eb->missed and reported
 * until it reads the status of that connector.
 */
#define UCSI_EXPERTBOOK_RETRIES	10
#define UCSI_EXPERTBOOK_RESETS	5	/* the core gives up before a sixth */
#define UCSI_EXPERTBOOK_SILENCE	msecs_to_jiffies(300)	/* an answer takes up to 40 ms */
#define UCSI_EXPERTBOOK_BUSY	msecs_to_jiffies(3000)
#define UCSI_EXPERTBOOK_EARLY	msecs_to_jiffies(60)	/* for the second notification */
#define UCSI_EXPERTBOOK_FLAGS	GENMASK(31, 25)		/* the CCI holds an answer */

static u32 ucsi_expertbook_add_missed(struct ucsi_acpi *ua, u32 cci)
{
	unsigned long missed = READ_ONCE(ua->eb.missed);

	if (missed && !UCSI_CCI_CONNECTOR(cci))
		cci |= __ffs(missed) << 1;

	return cci;
}

static int ucsi_expertbook_read_cci(struct ucsi *ucsi, u32 *cci)
{
	struct ucsi_acpi *ua = ucsi_get_drvdata(ucsi);

	*cci = ucsi_expertbook_add_missed(ua, READ_ONCE(ua->eb.answer));

	return 0;
}

/* The core uses this for a reset only. */
static int ucsi_expertbook_poll_cci(struct ucsi *ucsi, u32 *cci)
{
	struct ucsi_acpi *ua = ucsi_get_drvdata(ucsi);
	u32 answer;
	int ret;

	ret = ucsi_acpi_poll_cci(ucsi, cci);
	if (ret)
		return ret;

	answer = READ_ONCE(ua->eb.answer);
	if (answer)
		*cci = answer & UCSI_EXPERTBOOK_FLAGS;

	return 0;
}

static int ucsi_expertbook_async_control(struct ucsi *ucsi, u64 command)
{
	struct ucsi_acpi *ua = ucsi_get_drvdata(ucsi);
	struct ucsi_expertbook *eb = &ua->eb;

	guard(mutex)(&eb->lock);

	/* Sent in ucsi_expertbook_quiet(), see there. */
	if (eb->removing && command == UCSI_SET_NOTIFICATION_ENABLE)
		return 0;

	if (UCSI_COMMAND(command) == UCSI_ACK_CC_CI && eb->ack_change)
		command |= UCSI_ACK_CONNECTOR_CHANGE;
	if (UCSI_COMMAND(command) == UCSI_PPM_RESET)
		eb->missed = 0;

	eb->ack_change = false;
	eb->waiting = true;
	eb->replay = false;
	eb->busy = false;
	eb->early = 0;
	eb->retries = 0;
	WRITE_ONCE(eb->answer, 0);
	mod_delayed_work(system_dfl_wq, &eb->silence, UCSI_EXPERTBOOK_SILENCE);

	dev_dbg(ua->dev, "command %llx\n", command);
	return ucsi_acpi_async_control(ucsi, command);
}

static const struct ucsi_operations ucsi_expertbook_ops = {
	.read_version = ucsi_acpi_read_version,
	.read_cci = ucsi_expertbook_read_cci,
	.poll_cci = ucsi_expertbook_poll_cci,
	.read_message_in = ucsi_acpi_read_message_in,
	.write_message_out = ucsi_acpi_write_message_out,
	.sync_control = ucsi_sync_control_common,
	.async_control = ucsi_expertbook_async_control
};

/* Unlike async_control() this keeps ua->cmd, the command of the core. */
static void ucsi_expertbook_send(struct ucsi_acpi *ua, u64 command)
{
	dev_dbg(ua->dev, "rescue: command %llx\n", command);
	ua->eb.busy = false;
	ua->eb.early = 0;
	mod_delayed_work(system_dfl_wq, &ua->eb.silence, UCSI_EXPERTBOOK_SILENCE);
	memcpy(ua->base + UCSI_CONTROL, &command, sizeof(command));
	ucsi_acpi_dsm(ua, UCSI_DSM_FUNC_WRITE);
}

/* Acknowledge the changes of these connectors, then ua->cmd is sent again. */
static void ucsi_expertbook_rescue(struct ucsi_acpi *ua, unsigned long connectors)
{
	u64 command = UCSI_ACK_CC_CI | UCSI_ACK_CONNECTOR_CHANGE;
	bool ack = test_bit(ACK_PENDING, &ua->ucsi->flags);
	struct ucsi_expertbook *eb = &ua->eb;

	if (!eb->waiting || !(ack || test_bit(COMMAND_PENDING, &ua->ucsi->flags)))
		return;

	if (eb->retries++ >= UCSI_EXPERTBOOK_RETRIES)
		return;

	eb->missed |= connectors;
	rescued++;

	/* A lost ACK needs no replay, one ACK can hold both. */
	if (ack)
		command |= UCSI_ACK_COMMAND_COMPLETE;
	else
		eb->replay = true;
	ucsi_expertbook_send(ua, command);
}

static void ucsi_expertbook_reset_again(struct ucsi_acpi *ua)
{
	struct ucsi_expertbook *eb = &ua->eb;
	u32 cci;

	/* Usually there is no notification for this answer. */
	if (ucsi_acpi_poll_cci(ua->ucsi, &cci))
		return;

	if (cci & UCSI_CCI_RESET_COMPLETE) {
		eb->waiting = false;
		return;
	}

	if (eb->retries++ >= UCSI_EXPERTBOOK_RESETS)
		return;

	dev_info(ua->dev, "no answer to the reset (CCI %08x), sending it again\n", cci);
	rescued++;
	ucsi_expertbook_send(ua, ua->cmd);
	mod_delayed_work(system_dfl_wq, &eb->silence,
			 UCSI_EXPERTBOOK_SILENCE << eb->retries);
}

/* The answer to ua->cmd: returns the CCI without a change that is not real. */
static u32 ucsi_expertbook_answer(struct ucsi_acpi *ua, u32 cci)
{
	u32 asked = UCSI_DEFAULT_GET_CONNECTOR_NUMBER(ua->cmd);
	struct ucsi_expertbook *eb = &ua->eb;
	u32 con = UCSI_CCI_CONNECTOR(cci);
	u8 status[sizeof(eb->status[0])] = {};
	size_t len = UCSI_CCI_LENGTH(cci);
	bool same;

	if (!(cci & UCSI_CCI_COMMAND_COMPLETE))
		return cci;

	eb->ack_change = con;

	if (UCSI_COMMAND(ua->cmd) == UCSI_GET_CONNECTOR_STATUS &&
	    !(cci & UCSI_CCI_ERROR) && asked && asked <= UCSI_EXPERTBOOK_PORTS &&
	    len > sizeof(u16)) {
		eb->missed &= ~BIT(asked);

		len = min(len - sizeof(u16), sizeof(status));
		memcpy(status, ua->base + UCSI_MESSAGE_IN + sizeof(u16), len);
		same = !memcmp(status, eb->status[asked], sizeof(status));
		memcpy(eb->status[asked], status, sizeof(status));

		/* During init the core uses the whole status anyway. */
		if (con == asked &&
		    (same || !(ua->ucsi->ntfy & UCSI_ENABLE_NTFY_CONNECTOR_CHANGE)))
			return cci & ~GENMASK(7, 1);
	}

	if (con && con <= UCSI_EXPERTBOOK_PORTS)
		eb->missed |= BIT(con);

	return cci;
}

static bool ucsi_expertbook_is_answer(struct ucsi_acpi *ua, u32 cci)
{
	switch (UCSI_COMMAND(ua->cmd)) {
	case UCSI_PPM_RESET:
		return cci & UCSI_CCI_RESET_COMPLETE;
	case UCSI_ACK_CC_CI:
		return cci & UCSI_CCI_ACK_COMPLETE;
	default:
		return cci & UCSI_CCI_COMMAND_COMPLETE;
	}
}

static bool ucsi_expertbook_has_data(u64 command)
{
	switch (UCSI_COMMAND(command)) {
	case UCSI_GET_CAPABILITY:
	case UCSI_GET_CONNECTOR_CAPABILITY:
	case UCSI_GET_ALTERNATE_MODES:
	case UCSI_GET_CAM_SUPPORTED:
	case UCSI_GET_CURRENT_CAM:
	case UCSI_GET_PDOS:
	case UCSI_GET_CABLE_PROPERTY:
	case UCSI_GET_CONNECTOR_STATUS:
	case UCSI_GET_ERROR_STATUS:
		return true;
	default:
		return false;
	}
}

/* Returns the CCI for the core. */
static u32 ucsi_expertbook_handle(struct ucsi_acpi *ua, u32 cci)
{
	struct ucsi_expertbook *eb = &ua->eb;
	u32 con = UCSI_CCI_CONNECTOR(cci);

	if (eb->waiting && eb->replay && cci & UCSI_CCI_ACK_COMPLETE) {
		/* The change is acknowledged, now the lost command. */
		eb->replay = false;
		ucsi_expertbook_send(ua, ua->cmd);
		cci &= ~UCSI_EXPERTBOOK_FLAGS;
	} else if (eb->waiting && ucsi_expertbook_is_answer(ua, cci)) {
		cci = ucsi_expertbook_answer(ua, cci);
		eb->waiting = false;
		WRITE_ONCE(eb->answer, cci);
		cancel_delayed_work(&eb->silence);
	} else {
		if (con && con <= UCSI_EXPERTBOOK_PORTS)
			eb->missed |= BIT(con);

		if (cci & UCSI_EXPERTBOOK_FLAGS)
			/* A late answer to a command that was sent twice. */
			cci &= ~UCSI_EXPERTBOOK_FLAGS;
		else if (con && con <= UCSI_EXPERTBOOK_PORTS)
			ucsi_expertbook_rescue(ua, BIT(con));
	}

	return ucsi_expertbook_add_missed(ua, cci);
}

/* Called for every notification, returns the CCI for the core. */
static u32 ucsi_expertbook_check_event(struct ucsi_acpi *ua)
{
	struct ucsi_expertbook *eb = &ua->eb;
	u32 cci;

	ucsi_acpi_read_cci(ua->ucsi, &cci);
	dev_dbg(ua->dev, "answer %08x\n", cci);

	if (cci & UCSI_CCI_BUSY) {
		if (eb->waiting) {
			eb->busy = true;
			mod_delayed_work(system_dfl_wq, &eb->silence,
					 UCSI_EXPERTBOOK_BUSY);
		}
		return cci;
	}

	if (eb->early) {
		cci |= eb->early;
		eb->early = 0;
	} else if (eb->waiting && !eb->busy && cci & UCSI_CCI_COMMAND_COMPLETE &&
		   !(cci & (UCSI_CCI_ERROR | UCSI_CCI_NOT_SUPPORTED)) &&
		   eb->retries < UCSI_EXPERTBOOK_RETRIES / 2) {
		if (ucsi_expertbook_has_data(ua->cmd))
			cci &= ~UCSI_EXPERTBOOK_FLAGS;
		else if (!UCSI_CCI_CONNECTOR(cci))
			eb->early = cci;

		if (!UCSI_CCI_CONNECTOR(cci)) {
			mod_delayed_work(system_dfl_wq, &eb->silence,
					 UCSI_EXPERTBOOK_EARLY);
			return 0;
		}
	}

	return ucsi_expertbook_handle(ua, cci);
}

/*
 * Called with eb->lock held, so that no work for a connector is scheduled once
 * ucsi_expertbook_stop() is done. The core still has to get its answers then.
 */
static void ucsi_expertbook_report(struct ucsi_acpi *ua, u32 cci)
{
	if (ua->eb.removing)
		cci &= ~GENMASK(7, 1);

	ucsi_notify_common(ua->ucsi, cci);
}

static void ucsi_expertbook_notify(struct ucsi_acpi *ua)
{
	guard(mutex)(&ua->eb.lock);

	ucsi_expertbook_report(ua, ucsi_expertbook_check_event(ua));
}

/*
 * ucsi_unregister() cancels the work of the connectors and frees them while
 * notifications still come in. One with a connector change would schedule that
 * work again, and it would run on freed memory.
 */
static void ucsi_expertbook_stop(struct ucsi_acpi *ua)
{
	guard(mutex)(&ua->eb.lock);

	ua->eb.removing = true;
}

/*
 * ucsi_unregister() turns the notifications off before it waits for the work of
 * the connectors. A command of that work would then get no answer and time out
 * after 10 seconds, so turn them off when all of it is done.
 */
static void ucsi_expertbook_quiet(struct ucsi_acpi *ua)
{
	guard(mutex)(&ua->eb.lock);

	if (ua->eb.active)
		ucsi_acpi_async_control(ua->ucsi, UCSI_SET_NOTIFICATION_ENABLE);
}

/* The time for an answer is over. */
static void ucsi_expertbook_silence(struct work_struct *work)
{
	struct ucsi_acpi *ua = container_of(work, struct ucsi_acpi, eb.silence.work);
	unsigned int ports = min_t(unsigned int, ua->ucsi->cap.num_connectors,
				   UCSI_EXPERTBOOK_PORTS);
	struct ucsi_expertbook *eb = &ua->eb;
	u32 cci;

	guard(mutex)(&eb->lock);

	if (!eb->waiting)
		return;

	if (eb->early) {
		/* There was no change to report, so no second notification. */
		cci = eb->early;
		eb->early = 0;
		ucsi_expertbook_report(ua, ucsi_expertbook_handle(ua, cci));
		return;
	}

	dev_dbg(ua->dev, "no answer to %llx\n", ua->cmd);
	if (UCSI_COMMAND(ua->cmd) == UCSI_PPM_RESET) {
		ucsi_expertbook_reset_again(ua);
		return;
	}

	/* Nobody knows which connector it was, so let the core read all. */
	ucsi_expertbook_rescue(ua, ports ? GENMASK(ports, 1) : 0);
}

static const struct dmi_system_id ucsi_acpi_quirks[] = {
	{
		.matches = {
			DMI_MATCH(DMI_SYS_VENDOR, "Acer"),
			DMI_MATCH(DMI_PRODUCT_NAME, "Nitro ANV15-41"),
		},
		.driver_data = (void *)&ucsi_acer_ops,
	},
	{
		.matches = {
			DMI_MATCH(DMI_SYS_VENDOR, "ASUSTeK COMPUTER INC."),
			DMI_MATCH(DMI_BOARD_NAME, "GX650PI"),
		},
		.driver_data = (void *)&ucsi_acer_ops,
	},
	{
		.matches = {
			DMI_MATCH(DMI_SYS_VENDOR, "ASUSTeK COMPUTER INC."),
			DMI_MATCH(DMI_BOARD_NAME, "B3405CCA"),
		},
		.driver_data = (void *)&ucsi_expertbook_ops,
	},
	{
		.matches = {
			DMI_MATCH(DMI_SYS_VENDOR, "HP"),
			DMI_MATCH(DMI_BOARD_NAME, "8ED9"),
		},
		.driver_data = (void *)&ucsi_hp_ops,
	},
	{
		.matches = {
			DMI_MATCH(DMI_SYS_VENDOR, "LG Electronics"),
			DMI_MATCH(DMI_PRODUCT_FAMILY, "LG gram PC"),
			DMI_MATCH(DMI_PRODUCT_NAME, "90Q"),
		},
		.driver_data = (void *)&ucsi_gram_ops,
	},
	{
		.ident = "Dell XPS",
		.matches = {
			DMI_MATCH(DMI_SYS_VENDOR, "Dell Inc."),
			DMI_MATCH(DMI_PRODUCT_NAME, "XPS"),
		},
		.driver_data = (void *)&ucsi_dell_ops,
	},
	{ }
};

static void ucsi_acpi_notify(acpi_handle handle, u32 event, void *data)
{
	struct ucsi_acpi *ua = data;
	u32 cci;
	int ret;

	if (ua->eb.active) {
		ucsi_expertbook_notify(ua);
		return;
	}

	ret = ua->ucsi->ops->read_cci(ua->ucsi, &cci);
	if (ret)
		return;

	ucsi_notify_common(ua->ucsi, cci);
}

static int ucsi_acpi_probe(struct platform_device *pdev)
{
	struct acpi_device *adev = ACPI_COMPANION(&pdev->dev);
	const struct ucsi_operations *ops = &ucsi_acpi_ops;
	const struct dmi_system_id *id;
	struct ucsi_acpi *ua;
	struct resource *res;
	acpi_status status;
	int ret;

	if (adev->dep_unmet)
		return -EPROBE_DEFER;

	ua = devm_kzalloc(&pdev->dev, sizeof(*ua), GFP_KERNEL);
	if (!ua)
		return -ENOMEM;

	res = platform_get_resource(pdev, IORESOURCE_MEM, 0);
	if (!res) {
		dev_err(&pdev->dev, "missing memory resource\n");
		return -ENODEV;
	}

	ua->base = devm_memremap(&pdev->dev, res->start, resource_size(res), MEMREMAP_WB);
	if (IS_ERR(ua->base))
		return PTR_ERR(ua->base);

	ret = guid_parse(UCSI_DSM_UUID, &ua->guid);
	if (ret)
		return ret;

	ua->dev = &pdev->dev;

	id = dmi_first_match(ucsi_acpi_quirks);
	if (id)
		ops = id->driver_data;

	mutex_init(&ua->eb.lock);
	INIT_DELAYED_WORK(&ua->eb.silence, ucsi_expertbook_silence);
	ua->eb.active = ops == &ucsi_expertbook_ops;

	ua->ucsi = ucsi_create(&pdev->dev, ops);
	if (IS_ERR(ua->ucsi))
		return PTR_ERR(ua->ucsi);

	ucsi_set_drvdata(ua->ucsi, ua);

	status = acpi_install_notify_handler(ACPI_HANDLE(&pdev->dev),
					     ACPI_DEVICE_NOTIFY,
					     ucsi_acpi_notify, ua);
	if (ACPI_FAILURE(status)) {
		dev_err(&pdev->dev, "failed to install notify handler\n");
		ucsi_destroy(ua->ucsi);
		return -ENODEV;
	}

	ret = ucsi_register(ua->ucsi);
	if (ret) {
		acpi_remove_notify_handler(ACPI_HANDLE(&pdev->dev),
					   ACPI_DEVICE_NOTIFY,
					   ucsi_acpi_notify);
		ucsi_destroy(ua->ucsi);
		return ret;
	}

	platform_set_drvdata(pdev, ua);

	return 0;
}

static void ucsi_acpi_remove(struct platform_device *pdev)
{
	struct ucsi_acpi *ua = platform_get_drvdata(pdev);

	ucsi_expertbook_stop(ua);
	ucsi_unregister(ua->ucsi);
	ucsi_expertbook_quiet(ua);
	acpi_remove_notify_handler(ACPI_HANDLE(&pdev->dev), ACPI_DEVICE_NOTIFY,
				   ucsi_acpi_notify);
	cancel_delayed_work_sync(&ua->eb.silence);
	ucsi_destroy(ua->ucsi);
}

static int ucsi_acpi_suspend(struct device *dev)
{
	struct ucsi_acpi *ua = dev_get_drvdata(dev);

	return ucsi_suspend(ua->ucsi);
}

static int ucsi_acpi_resume(struct device *dev)
{
	struct ucsi_acpi *ua = dev_get_drvdata(dev);

	return ucsi_resume(ua->ucsi);
}

static DEFINE_SIMPLE_DEV_PM_OPS(ucsi_acpi_pm_ops, ucsi_acpi_suspend,
				ucsi_acpi_resume);

static const struct acpi_device_id ucsi_acpi_match[] = {
	{ "PNP0CA0", 0 },
	{ },
};
MODULE_DEVICE_TABLE(acpi, ucsi_acpi_match);

static struct platform_driver ucsi_acpi_platform_driver = {
	.driver = {
		.name = "ucsi_acpi",
		.pm = pm_ptr(&ucsi_acpi_pm_ops),
		.acpi_match_table = ACPI_PTR(ucsi_acpi_match),
	},
	.probe = ucsi_acpi_probe,
	.remove = ucsi_acpi_remove,
};

module_platform_driver(ucsi_acpi_platform_driver);

MODULE_AUTHOR("Heikki Krogerus <heikki.krogerus@linux.intel.com>");
MODULE_LICENSE("GPL v2");
MODULE_VERSION("expertbook-6");
MODULE_DESCRIPTION("UCSI ACPI driver");
