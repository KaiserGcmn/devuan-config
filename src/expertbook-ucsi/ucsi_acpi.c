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

struct ucsi_acpi {
	struct device *dev;
	struct ucsi *ucsi;
	void *base;
	bool check_bogus_event;
	guid_t guid;
	u64 cmd;

	/* ASUS ExpertBook B3405CCA, see ucsi_expertbook_check_event() */
	bool lost_answers;
	struct mutex lock;		/* mailbox writes and the fields below */
	bool waiting;			/* cmd is written and not answered yet */
	bool replay;			/* send cmd again after the next ACK */
	unsigned int retries;		/* for cmd */
	unsigned long missed;		/* changes acknowledged before reading the status */
};

static unsigned int rescued;
module_param(rescued, uint, 0444);
MODULE_PARM_DESC(rescued, "Commands rescued after a connector change came in place of the answer");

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
 * The EC of the ASUS ExpertBook B3405CCA (firmware 3.25 and 3.26) sometimes
 * answers a command with a CCI that holds nothing but a connector change. The
 * command is lost then, and the EC ignores all others until the change is
 * acknowledged or the PPM is reset. This happens during init as well, where
 * the core has no reason to acknowledge a change, so the init times out.
 *
 * Acknowledge the change at once and send the lost command again. The core may
 * not have seen the change yet, so remember it in ua->missed: read_cci() keeps
 * reporting it, and the next status of that connector says that it changed.
 */
#define UCSI_EXPERTBOOK_RETRIES	10

static int ucsi_expertbook_read_cci(struct ucsi *ucsi, u32 *cci)
{
	struct ucsi_acpi *ua = ucsi_get_drvdata(ucsi);
	unsigned long missed = READ_ONCE(ua->missed);

	ucsi_acpi_read_cci(ucsi, cci);
	if (missed && !UCSI_CCI_CONNECTOR(*cci))
		*cci |= __ffs(missed) << 1;

	return 0;
}

static int ucsi_expertbook_async_control(struct ucsi *ucsi, u64 command)
{
	struct ucsi_acpi *ua = ucsi_get_drvdata(ucsi);

	guard(mutex)(&ua->lock);

	ua->waiting = true;
	ua->replay = false;
	ua->retries = 0;
	if (UCSI_COMMAND(command) == UCSI_PPM_RESET)
		ua->missed = 0;

	dev_dbg(ua->dev, "command %llx\n", command);
	return ucsi_acpi_async_control(ucsi, command);
}

static int ucsi_expertbook_sync_control(struct ucsi *ucsi, u64 command, u32 *cci,
					void *val, size_t len, void *msg_out,
					size_t msg_out_size)
{
	struct ucsi_acpi *ua = ucsi_get_drvdata(ucsi);
	int ret;

	ret = ucsi_sync_control_common(ucsi, command, cci, val, len,
				       msg_out, msg_out_size);
	if (ret < 0 || UCSI_COMMAND(command) != UCSI_GET_CONNECTOR_STATUS ||
	    !val || *cci & UCSI_CCI_ERROR || !(*cci & UCSI_CCI_COMMAND_COMPLETE))
		return ret;

	if (test_and_clear_bit(UCSI_DEFAULT_GET_CONNECTOR_NUMBER(command), &ua->missed))
		*(u16 *)val |= UCSI_CONSTAT_CONNECT_CHANGE |
			       UCSI_CONSTAT_POWER_DIR_CHANGE |
			       UCSI_CONSTAT_POWER_OPMODE_CHANGE;

	return ret;
}

static const struct ucsi_operations ucsi_expertbook_ops = {
	.read_version = ucsi_acpi_read_version,
	.read_cci = ucsi_expertbook_read_cci,
	.poll_cci = ucsi_acpi_poll_cci,
	.read_message_in = ucsi_acpi_read_message_in,
	.write_message_out = ucsi_acpi_write_message_out,
	.sync_control = ucsi_expertbook_sync_control,
	.async_control = ucsi_expertbook_async_control
};

static void ucsi_expertbook_send(struct ucsi_acpi *ua, u64 command)
{
	dev_dbg(ua->dev, "rescue: command %llx\n", command);
	memcpy(ua->base + UCSI_CONTROL, &command, sizeof(command));
	ucsi_acpi_dsm(ua, UCSI_DSM_FUNC_WRITE);
}

/* Called for every notification, returns the CCI for the core. */
static u32 ucsi_expertbook_check_event(struct ucsi_acpi *ua)
{
	u64 command = UCSI_ACK_CC_CI | UCSI_ACK_CONNECTOR_CHANGE;
	unsigned long missed = READ_ONCE(ua->missed);
	bool ack, pending;
	u32 cci, con;

	guard(mutex)(&ua->lock);

	ucsi_acpi_read_cci(ua->ucsi, &cci);
	dev_dbg(ua->dev, "answer %08x\n", cci);
	con = UCSI_CCI_CONNECTOR(cci);
	if (missed && !con)
		cci |= __ffs(missed) << 1;

	if (cci & UCSI_CCI_BUSY)
		return cci;

	/* The change is acknowledged, now the lost command. */
	if (ua->replay && cci & UCSI_CCI_ACK_COMPLETE) {
		ua->replay = false;
		ucsi_expertbook_send(ua, ua->cmd);
		return cci & ~UCSI_CCI_ACK_COMPLETE;
	}

	if (cci & GENMASK(31, 25)) {
		ua->waiting = false;
		return cci;
	}

	ack = test_bit(ACK_PENDING, &ua->ucsi->flags);
	pending = ack || test_bit(COMMAND_PENDING, &ua->ucsi->flags);
	if (!con || con >= BITS_PER_LONG || !ua->waiting || !pending)
		return cci;

	if (ua->retries++ >= UCSI_EXPERTBOOK_RETRIES)
		return cci;

	set_bit(con, &ua->missed);
	rescued++;

	/* A lost ACK needs no replay, one ACK can hold both. */
	if (ack)
		command |= UCSI_ACK_COMMAND_COMPLETE;
	else
		ua->replay = true;
	ucsi_expertbook_send(ua, command);

	return cci;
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

	if (ua->lost_answers) {
		ucsi_notify_common(ua->ucsi, ucsi_expertbook_check_event(ua));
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

	mutex_init(&ua->lock);
	ua->lost_answers = ops == &ucsi_expertbook_ops;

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

	ucsi_unregister(ua->ucsi);
	ucsi_destroy(ua->ucsi);

	acpi_remove_notify_handler(ACPI_HANDLE(&pdev->dev), ACPI_DEVICE_NOTIFY,
				   ucsi_acpi_notify);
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
MODULE_VERSION("expertbook-1");
MODULE_DESCRIPTION("UCSI ACPI driver");
